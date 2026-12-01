"""Security regression tests for the quarantine-first file registry."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 - register ORM metadata
from app.api.routes import files as file_routes
from app.core.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AuditEvent, Membership, User
from app.storage import LocalFilesystemObjectStorage

PDF = b"%PDF-1.7\nHIJAZ ONE test document\n"


@pytest.fixture
def file_client(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "secret_key", "test-only-signing-key-not-for-production")
    monkeypatch.setattr(settings, "require_email_verification", True)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    previous_storage = getattr(app.state, "object_storage", None)
    previous_scanner = getattr(app.state, "file_scanner", None)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db
    storage = LocalFilesystemObjectStorage(tmp_path / "objects")
    app.state.object_storage = storage
    app.state.file_scanner = None
    try:
        with TestClient(app) as client:
            yield client, sessions, storage
    finally:
        app.dependency_overrides.clear()
        app.state.object_storage = previous_storage
        app.state.file_scanner = previous_scanner
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


class CleanScanner:
    def scan(self, content: bytes, *, media_type: str) -> str:
        assert content
        assert media_type in {"application/pdf", "text/plain"}
        return "clean"


class InfectedScanner:
    def scan(self, content: bytes, *, media_type: str) -> str:
        return "infected"


class BrokenScanner:
    def scan(self, content: bytes, *, media_type: str) -> str:
        raise RuntimeError("scanner credentials must not leak")


class FailOnceDeleteStorage:
    def __init__(self, delegate):
        self.delegate = delegate
        self.fail = True

    def put(self, key, data, *, content_type=None):
        return self.delegate.put(key, data, content_type=content_type)

    def get(self, key):
        return self.delegate.get(key)

    def exists(self, key):
        return self.delegate.exists(key)

    def delete(self, key):
        if self.fail:
            self.fail = False
            raise RuntimeError("private provider detail")
        return self.delegate.delete(key)


def upload(client, token, *, filename="invoice.pdf", content=PDF, organization_id=None):
    params = {"filename": filename}
    if organization_id is not None:
        params["organization_id"] = organization_id
    return client.post(
        "/api/v1/me/files",
        params=params,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "text/html",
        },
        content=content,
    )


def test_upload_is_quarantined_without_scanner_and_owner_only(
    file_client, verified_user_factory
):
    client, sessions, _storage = file_client
    owner_token = verified_user_factory(client, "file-owner@example.com")
    uploaded = upload(client, owner_token)
    assert uploaded.status_code == 201, uploaded.text
    item = uploaded.json()
    assert item["scan_status"] == "quarantined"
    assert item["media_type"] == "application/pdf"
    assert "object_key" not in item

    headers = {"Authorization": f"Bearer {owner_token}"}
    assert client.get(f"/api/v1/me/files/{item['id']}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/me/files/{item['id']}/content", headers=headers).status_code == 423

    outsider_token = verified_user_factory(client, "file-outsider@example.com")
    outsider_headers = {"Authorization": f"Bearer {outsider_token}"}
    assert client.get(f"/api/v1/me/files/{item['id']}", headers=outsider_headers).status_code == 404
    assert client.get(f"/api/v1/me/files/{item['id']}/content", headers=outsider_headers).status_code == 404
    assert client.get("/api/v1/me/files", headers=outsider_headers).json() == []

    with sessions() as db:
        event_row = db.scalar(
            select(AuditEvent).where(AuditEvent.entity_id == item["id"])
        )
        assert event_row is not None
        assert event_row.action == "file.uploaded"
        assert "filename" not in event_row.details
        assert "object_key" not in event_row.details
        assert event_row.details["scan_status"] == "quarantined"


def test_trusted_clean_scanner_allows_attachment_download_with_sniffed_type(
    file_client, verified_user_factory
):
    client, _sessions, _storage = file_client
    app.state.file_scanner = CleanScanner()
    token = verified_user_factory(client, "file-clean@example.com")
    uploaded = upload(client, token)
    assert uploaded.status_code == 201, uploaded.text
    item = uploaded.json()
    assert item["scan_status"] == "clean"
    assert item["media_type"] == "application/pdf"

    downloaded = client.get(
        f"/api/v1/me/files/{item['id']}/content",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert downloaded.status_code == 200
    assert downloaded.content == PDF
    assert downloaded.headers["content-type"].startswith("application/pdf")
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert downloaded.headers["cache-control"] == "private, no-store"


def test_organization_upload_requires_membership_and_is_not_shared_by_default(
    file_client, verified_user_factory
):
    client, sessions, _storage = file_client
    owner_token = verified_user_factory(client, "file-org-owner@example.com")
    organization = client.post(
        "/api/v1/organizations",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "Private file organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]

    outsider_token = verified_user_factory(client, "file-org-outsider@example.com")
    denied = upload(client, outsider_token, organization_id=organization_id)
    assert denied.status_code == 404

    item_response = upload(client, owner_token, organization_id=organization_id)
    assert item_response.status_code == 201, item_response.text
    item_id = item_response.json()["id"]

    with sessions() as db:
        member = db.scalar(select(User).where(User.email == "file-org-outsider@example.com"))
        db.add(Membership(
            user_id=member.id, organization_id=organization_id, role="member"
        ))
        db.commit()

    member_headers = {"Authorization": f"Bearer {outsider_token}"}
    assert client.get(f"/api/v1/me/files/{item_id}", headers=member_headers).status_code == 404
    assert client.get(
        "/api/v1/me/files",
        params={"organization_id": organization_id},
        headers=member_headers,
    ).json() == []
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    assert client.get(f"/api/v1/me/files/{item_id}", headers=owner_headers).status_code == 200


def test_unsupported_content_filename_and_upload_size_are_rejected(
    file_client, verified_user_factory, monkeypatch
):
    client, _sessions, _storage = file_client
    token = verified_user_factory(client, "file-validation@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    unsupported = client.post(
        "/api/v1/me/files",
        params={"filename": "unknown.bin"},
        headers=headers,
        content=b"\x00\xff\x00",
    )
    assert unsupported.status_code == 415
    bad_name = upload(client, token, filename="../private.pdf")
    assert bad_name.status_code == 422

    monkeypatch.setattr(file_routes, "MAX_FILE_BYTES", 4)
    too_large = client.post(
        "/api/v1/me/files",
        params={"filename": "large.txt"},
        headers=headers,
        content=b"12345",
    )
    assert too_large.status_code == 413


def test_scanner_errors_fail_closed_and_infected_files_are_never_downloadable(
    file_client, verified_user_factory
):
    client, _sessions, storage = file_client
    app.state.file_scanner = BrokenScanner()
    broken_token = verified_user_factory(client, "file-scan-error@example.com")
    quarantined = upload(client, broken_token)
    assert quarantined.status_code == 201
    assert quarantined.json()["scan_status"] == "quarantined"
    assert "credentials" not in quarantined.text

    app.state.file_scanner = InfectedScanner()
    files_before = [path for path in storage.root.rglob("*") if path.is_file()]
    infected_token = verified_user_factory(client, "file-infected@example.com")
    infected = upload(client, infected_token)
    assert infected.status_code == 201
    assert infected.json()["scan_status"] == "rejected"
    denied = client.get(
        f"/api/v1/me/files/{infected.json()['id']}/content",
        headers={"Authorization": f"Bearer {infected_token}"},
    )
    assert denied.status_code == 423
    files_after = [path for path in storage.root.rglob("*") if path.is_file()]
    assert files_after == files_before


def test_delete_pending_denies_download_and_retries_idempotently(
    file_client, verified_user_factory
):
    client, _sessions, storage = file_client
    app.state.file_scanner = CleanScanner()
    token = verified_user_factory(client, "file-delete@example.com")
    uploaded = upload(client, token)
    assert uploaded.status_code == 201
    item_id = uploaded.json()["id"]
    app.state.object_storage = FailOnceDeleteStorage(storage)
    headers = {"Authorization": f"Bearer {token}"}

    first = client.delete(f"/api/v1/me/files/{item_id}", headers=headers)
    assert first.status_code == 503
    blocked = client.get(f"/api/v1/me/files/{item_id}/content", headers=headers)
    assert blocked.status_code == 423
    second = client.delete(f"/api/v1/me/files/{item_id}", headers=headers)
    assert second.status_code == 204
    third = client.delete(f"/api/v1/me/files/{item_id}", headers=headers)
    assert third.status_code == 204


def test_file_endpoints_fail_closed_when_storage_is_not_configured(
    file_client, verified_user_factory
):
    client, _sessions, _storage = file_client
    token = verified_user_factory(client, "file-storage-disabled@example.com")
    app.state.object_storage = None
    response = upload(client, token)
    assert response.status_code == 503
