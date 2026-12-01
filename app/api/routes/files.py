"""Owner-scoped, quarantine-first file upload and retrieval API."""

from __future__ import annotations

from hashlib import sha256
from typing import Any
from unicodedata import normalize
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.audit import record_audit_event
from app.db import get_db
from app.file_scanning import ContentScanner
from app.models import Membership, StoredObject, User, utc_now
from app.storage import ObjectStorage

router = APIRouter(tags=["files"])
MAX_FILE_BYTES = 25 * 1024 * 1024
_ALLOWED_MEDIA_TYPES = frozenset({
    "application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "text/plain",
})


def get_object_storage(request: Request) -> ObjectStorage:
    """Resolve an explicitly injected backend; no provider is created implicitly."""
    storage = getattr(request.app.state, "object_storage", None)
    if storage is None or not isinstance(storage, ObjectStorage):
        raise HTTPException(status_code=503, detail="Object storage is not configured")
    return storage


def get_content_scanner(request: Request) -> ContentScanner | None:
    """Resolve a trusted host-provided scanner; absence is fail-closed quarantine."""
    scanner = getattr(request.app.state, "file_scanner", None)
    if scanner is None or not callable(getattr(scanner, "scan", None)):
        return None
    return scanner


def _require_verified_email(user: User) -> None:
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Verified email required")


def _require_membership(db: Session, user_id: str, organization_id: str) -> None:
    membership_id = db.scalar(
        select(Membership.id).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
        )
    )
    if membership_id is None:
        raise HTTPException(status_code=404, detail="Organization not found")


def _validate_filename(filename: str) -> str:
    value = normalize("NFC", filename).strip()
    if (
        not value
        or value in {".", ".."}
        or len(value.encode("utf-8")) > 255
        or "/" in value
        or "\\" in value
        or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)
    ):
        raise HTTPException(status_code=422, detail="File name is invalid")
    return value


def _detect_media_type(content: bytes) -> str:
    """Use bounded signature/UTF-8 checks, never the caller's Content-Type."""
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if b"\x00" not in content:
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            decoded = ""
        if decoded and all(
            ord(char) >= 32 or char in "\t\n\r" for char in decoded
        ):
            return "text/plain"
    raise HTTPException(status_code=415, detail="File type is not supported")


async def _read_bounded_body(request: Request) -> bytes:
    declared_length: int | None = None
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        if not raw_length.isdecimal():
            raise HTTPException(status_code=400, detail="Content-Length is invalid")
        declared_length = int(raw_length)
        if declared_length > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds the upload limit")

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds the upload limit")
        chunks.append(chunk)

    if declared_length is not None and declared_length != total:
        raise HTTPException(status_code=400, detail="Content-Length does not match the body")
    if total == 0:
        raise HTTPException(status_code=422, detail="File is empty")
    return b"".join(chunks)


def _payload(item: StoredObject) -> dict[str, Any]:
    """Never return the provider object key or storage credentials."""
    return {
        "id": item.id,
        "organization_id": item.organization_id,
        "filename": item.original_filename,
        "media_type": item.media_type,
        "size_bytes": item.size_bytes,
        "sha256": item.sha256,
        "scan_status": item.scan_status,
        "created_at": item.created_at,
    }


def _owned_object(
    db: Session, user: User, object_id: str, *, include_deleted: bool = False
) -> StoredObject:
    statement = select(StoredObject).where(
        StoredObject.id == object_id,
        StoredObject.owner_user_id == user.id,
    )
    if not include_deleted:
        statement = statement.where(StoredObject.scan_status != "deleted")
    item = db.scalar(statement)
    if item is None:
        raise HTTPException(status_code=404, detail="File not found")
    if item.organization_id is not None:
        _require_membership(db, user.id, item.organization_id)
    return item


@router.post("/me/files", status_code=status.HTTP_201_CREATED)
async def upload_file(
    request: Request,
    filename: str = Query(min_length=1, max_length=255),
    organization_id: str | None = Query(default=None, max_length=36),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
    scanner: ContentScanner | None = Depends(get_content_scanner),
) -> dict[str, Any]:
    _require_verified_email(user)
    safe_filename = _validate_filename(filename)
    if organization_id is not None:
        _require_membership(db, user.id, organization_id)

    content = await _read_bounded_body(request)
    media_type = _detect_media_type(content)
    if media_type not in _ALLOWED_MEDIA_TYPES:
        raise HTTPException(status_code=415, detail="File type is not supported")

    object_key = f"v1/{uuid4().hex}"
    try:
        storage.put(object_key, content, content_type=media_type)
    except Exception:
        raise HTTPException(status_code=503, detail="File storage is temporarily unavailable") from None

    verdict = "unavailable"
    if scanner is not None:
        try:
            verdict = scanner.scan(content, media_type=media_type)
        except Exception:
            verdict = "unavailable"
    if verdict == "clean":
        scan_status = "clean"
    elif verdict == "infected":
        scan_status = "rejected"
    else:
        scan_status = "quarantined"

    item = StoredObject(
        owner_user_id=user.id,
        organization_id=organization_id,
        object_key=object_key,
        original_filename=safe_filename,
        media_type=media_type,
        size_bytes=len(content),
        sha256=sha256(content).hexdigest(),
        scan_status=scan_status,
    )
    db.add(item)
    try:
        db.flush()
        record_audit_event(
        db,
        actor_user_id=user.id,
        organization_id=organization_id,
        action="file.uploaded",
        entity_type="stored_object",
        entity_id=item.id,
        details={
            "media_type": media_type,
            "size_bytes": len(content),
            "scan_status": scan_status,
            "scope": "organization" if organization_id else "user",
        },
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete(object_key)
        except Exception:
            pass
        raise HTTPException(status_code=503, detail="File metadata could not be saved") from None

    if scan_status == "rejected":
        try:
            storage.delete(object_key)
        except Exception:
            # Rejected metadata remains inaccessible and can be deleted by its owner.
            pass
    db.refresh(item)
    return _payload(item)


@router.get("/me/files")
def list_my_files(
    organization_id: str | None = Query(default=None, max_length=36),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    if organization_id is not None:
        _require_membership(db, user.id, organization_id)
    rows = db.scalars(
        select(StoredObject)
        .where(
            StoredObject.owner_user_id == user.id,
            StoredObject.organization_id == organization_id,
            StoredObject.scan_status != "deleted",
        )
        .order_by(StoredObject.created_at.desc())
        .limit(limit)
    ).all()
    return [_payload(item) for item in rows]


@router.get("/me/files/{object_id}")
def get_my_file(
    object_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _payload(_owned_object(db, user, object_id))


@router.get("/me/files/{object_id}/content")
def download_my_file(
    object_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
) -> Response:
    item = _owned_object(db, user, object_id)
    if item.scan_status != "clean":
        raise HTTPException(status_code=423, detail="File is quarantined or unavailable")
    try:
        content = storage.get(item.object_key)
    except Exception:
        raise HTTPException(status_code=503, detail="File storage is temporarily unavailable") from None

    filename = quote(item.original_filename, safe="")
    return Response(
        content=content,
        media_type=item.media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "X-Download-Options": "noopen",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


@router.delete("/me/files/{object_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_file(
    object_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
) -> Response:
    item = _owned_object(db, user, object_id, include_deleted=True)
    if item.scan_status == "deleted":
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    if item.scan_status != "delete_pending":
        item.scan_status = "delete_pending"
        item.updated_at = utc_now()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(status_code=503, detail="File deletion could not be queued") from None

    try:
        storage.delete(item.object_key)
    except Exception:
        # The committed delete_pending state denies downloads and makes retries safe.
        raise HTTPException(status_code=503, detail="File deletion is pending retry") from None

    deleted_at = utc_now()
    item.scan_status = "deleted"
    item.deleted_at = deleted_at
    item.updated_at = deleted_at
    record_audit_event(
        db,
        actor_user_id=user.id,
        organization_id=item.organization_id,
        action="file.deleted",
        entity_type="stored_object",
        entity_id=item.id,
        details={
            "media_type": item.media_type,
            "size_bytes": item.size_bytes,
            "scan_status": "deleted",
            "scope": "organization" if item.organization_id else "user",
        },
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        # The persisted delete_pending state makes a subsequent retry safe.
        raise HTTPException(status_code=503, detail="File deletion is pending retry") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
