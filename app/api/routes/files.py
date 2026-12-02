"""Owner-scoped, quarantine-first file upload and retrieval API."""

from __future__ import annotations

from hashlib import sha256
from typing import Any, Literal
from unicodedata import normalize
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_active_role
from app.audit import record_audit_event
from app.db import get_db
from app.file_scanning import ContentScanner
from app.models import (
    ConstructionBoqItem, ConstructionProject, Membership, RoleDefinition,
    StoredObject, StoredObjectAttachment, User, UserRoleEntitlement, utc_now,
)
from app.storage import ObjectStorage

router = APIRouter(tags=["files"])
MAX_FILE_BYTES = 25 * 1024 * 1024
_ALLOWED_MEDIA_TYPES = frozenset({
    "application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "text/plain",
})


class AttachmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_type: Literal["construction_project", "construction_boq_item"]
    resource_id: str = Field(min_length=1, max_length=36)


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


def _resolve_construction_project(
    db: Session,
    user: User,
    resource_type: str,
    resource_id: str,
    *,
    permission: Literal["read", "manage"],
) -> ConstructionProject:
    """Resolve only supported resources and reuse their exact tenant/role boundary."""
    if resource_type == "construction_project":
        statement = select(ConstructionProject).where(
            ConstructionProject.id == resource_id
        )
        if permission == "manage":
            statement = statement.with_for_update()
        project = db.scalar(statement)
    elif resource_type == "construction_boq_item":
        boq_item = db.scalar(
            select(ConstructionBoqItem).where(ConstructionBoqItem.id == resource_id)
        )
        project = None
        if boq_item is not None:
            statement = select(ConstructionProject).where(
                ConstructionProject.id == boq_item.project_id,
                ConstructionProject.organization_id == boq_item.organization_id,
            )
            if permission == "manage":
                statement = statement.with_for_update()
            project = db.scalar(statement)
    else:
        raise HTTPException(status_code=404, detail="Construction resource not found")

    if project is None:
        raise HTTPException(status_code=404, detail="Construction resource not found")

    membership_statement = select(Membership).where(
        Membership.user_id == user.id,
        Membership.organization_id == project.organization_id,
    )
    if permission == "manage":
        membership_statement = membership_statement.with_for_update()
    membership = db.scalar(membership_statement)
    if membership is None:
        raise HTTPException(status_code=404, detail="Construction resource not found")

    # Reuse the construction API's exact active-role policy in this organization.
    entitlement = require_active_role(
        "construction_provider", organization_scoped=True
    )(user, db, project.organization_id)
    if permission == "manage":
        locked_entitlement = db.scalar(
            select(UserRoleEntitlement)
            .where(UserRoleEntitlement.id == entitlement.id)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        locked_role = db.scalar(
            select(RoleDefinition)
            .where(RoleDefinition.role_key == "construction_provider")
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        if locked_entitlement is None or locked_role is None:
            raise HTTPException(status_code=403, detail="Active construction role required")
        # Refresh identity-map state under lock, then recheck lifecycle/payment/age/expiry.
        require_active_role(
            "construction_provider", organization_scoped=True
        )(user, db, project.organization_id)

    if permission == "manage" and not (
        membership.role in {"owner", "admin"}
        or project.created_by_user_id == user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Project creator or organization owner/admin required",
        )
    return project


def _readable_object(db: Session, user: User, object_id: str) -> StoredObject:
    """Allow owner access or a clean file attached to a resource the caller can read."""
    item = db.scalar(
        select(StoredObject).where(
            StoredObject.id == object_id,
            StoredObject.scan_status != "deleted",
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="File not found")
    if item.owner_user_id == user.id:
        if item.organization_id is not None:
            _require_membership(db, user.id, item.organization_id)
        return item
    if item.scan_status != "clean" or item.organization_id is None:
        raise HTTPException(status_code=404, detail="File not found")

    attachments = db.scalars(
        select(StoredObjectAttachment).where(
            StoredObjectAttachment.object_id == item.id,
            StoredObjectAttachment.organization_id == item.organization_id,
        )
    ).all()
    for attachment in attachments:
        try:
            _resolve_construction_project(
                db, user, attachment.resource_type, attachment.resource_id,
                permission="read",
            )
        except HTTPException:
            continue
        return item
    raise HTTPException(status_code=404, detail="File not found")


def _attachment_payload(
    attachment: StoredObjectAttachment, item: StoredObject
) -> dict[str, Any]:
    return {
        "attachment_id": attachment.id,
        "resource_type": attachment.resource_type,
        "resource_id": attachment.resource_id,
        **_payload(item),
    }


@router.post("/me/files/{object_id}/attachments", status_code=status.HTTP_201_CREATED)
def attach_file_to_construction_resource(
    object_id: str,
    payload: AttachmentCreate,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = _owned_object(db, user, object_id)
    if item.scan_status != "clean":
        raise HTTPException(status_code=423, detail="Only clean files can be attached")
    project = _resolve_construction_project(
        db, user, payload.resource_type, payload.resource_id, permission="manage"
    )
    if item.organization_id != project.organization_id:
        raise HTTPException(
            status_code=409,
            detail="File and construction resource must belong to the same organization",
        )

    existing = db.scalar(
        select(StoredObjectAttachment).where(
            StoredObjectAttachment.object_id == item.id,
            StoredObjectAttachment.resource_type == payload.resource_type,
            StoredObjectAttachment.resource_id == payload.resource_id,
        )
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _attachment_payload(existing, item)

    attachment = StoredObjectAttachment(
        object_id=item.id,
        organization_id=project.organization_id,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        attached_by_user_id=user.id,
    )
    db.add(attachment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(StoredObjectAttachment).where(
                StoredObjectAttachment.object_id == item.id,
                StoredObjectAttachment.resource_type == payload.resource_type,
                StoredObjectAttachment.resource_id == payload.resource_id,
            )
        )
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return _attachment_payload(existing, item)
        raise HTTPException(status_code=409, detail="File attachment could not be created") from None

    record_audit_event(
        db,
        actor_user_id=user.id,
        organization_id=project.organization_id,
        action="file.attached",
        entity_type="stored_object_attachment",
        entity_id=attachment.id,
        details={"scope": "organization"},
    )
    db.commit()
    db.refresh(attachment)
    return _attachment_payload(attachment, item)


@router.get("/organizations/{organization_id}/construction/projects/{project_id}/attachments")
def list_construction_project_attachments(
    organization_id: str,
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project = _resolve_construction_project(
        db, user, "construction_project", project_id, permission="read"
    )
    if project.organization_id != organization_id:
        raise HTTPException(status_code=404, detail="Construction project not found")

    boq_ids = select(ConstructionBoqItem.id).where(
        ConstructionBoqItem.project_id == project.id,
        ConstructionBoqItem.organization_id == project.organization_id,
    )
    resource_filter = or_(
        and_(
            StoredObjectAttachment.resource_type == "construction_project",
            StoredObjectAttachment.resource_id == project.id,
        ),
        and_(
            StoredObjectAttachment.resource_type == "construction_boq_item",
            StoredObjectAttachment.resource_id.in_(boq_ids),
        ),
    )
    rows = db.execute(
        select(StoredObjectAttachment, StoredObject)
        .join(StoredObject, StoredObject.id == StoredObjectAttachment.object_id)
        .where(
            StoredObjectAttachment.organization_id == project.organization_id,
            StoredObject.organization_id == project.organization_id,
            resource_filter,
            StoredObject.scan_status == "clean",
        )
        .order_by(StoredObjectAttachment.created_at.desc(), StoredObjectAttachment.id)
        .limit(100)
    ).all()
    return [_attachment_payload(attachment, item) for attachment, item in rows]


@router.delete(
    "/me/files/{object_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def detach_file_from_construction_resource(
    object_id: str,
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    item = _owned_object(db, user, object_id, include_deleted=True)
    attachment = db.scalar(
        select(StoredObjectAttachment).where(
            StoredObjectAttachment.id == attachment_id,
            StoredObjectAttachment.object_id == item.id,
        )
    )
    if attachment is None:
        raise HTTPException(status_code=404, detail="File attachment not found")
    _resolve_construction_project(
        db, user, attachment.resource_type, attachment.resource_id,
        permission="manage",
    )
    db.delete(attachment)
    record_audit_event(
        db,
        actor_user_id=user.id,
        organization_id=attachment.organization_id,
        action="file.detached",
        entity_type="stored_object_attachment",
        entity_id=attachment.id,
        details={"scope": "organization"},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    return _payload(_readable_object(db, user, object_id))


@router.get("/me/files/{object_id}/content")
def download_my_file(
    object_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
) -> Response:
    item = _readable_object(db, user, object_id)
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

    db.execute(
        delete(StoredObjectAttachment).where(
            StoredObjectAttachment.object_id == item.id
        )
    )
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
