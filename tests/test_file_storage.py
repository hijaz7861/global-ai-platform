"""Security regression tests for the quarantine-first file registry."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, delete, select, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 - register ORM metadata
from app.api.routes import files as file_routes
from app.core.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import (
    AuditEvent, Membership, RoleDefinition, StoredObject, StoredObjectAttachment,
    User, UserRoleEntitlement, utc_now,
)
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
    with sessions() as db:
        db.add(RoleDefinition(
            role_key="construction_provider",
            display_name="Construction Service Provider",
            description="Construction project access",
            min_age=18,
            fee_amount_minor=0,
            fee_currency="PKR",
            requires_review=True,
            is_active=True,
        ))
        db.commit()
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



def _grant_construction_role(sessions, email: str, organization_id: str) -> None:
    with sessions() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        db.add(UserRoleEntitlement(
            user_id=user.id,
            role_key="construction_provider",
            organization_id=organization_id,
            status="active",
            payment_status="not_required",
            fee_amount_minor=0,
            fee_currency="PKR",
            age_verified=True,
            activated_at=utc_now(),
        ))
        db.commit()


def _create_construction_project(client, token: str, organization_id: str) -> str:
    headers = {"Authorization": f"Bearer {token}"}
    created_client = client.post(
        f"/api/v1/organizations/{organization_id}/construction/clients",
        headers=headers,
        json={"display_name": "Attachment test client", "city": "Mianwali"},
    )
    assert created_client.status_code == 201, created_client.text
    project = client.post(
        f"/api/v1/organizations/{organization_id}/construction/projects",
        headers=headers,
        json={
            "client_id": created_client.json()["id"],
            "title": "Attachment test project",
            "work_type": "grey_structure",
            "contract_type": "labour_material",
            "contract_amount_minor": 250000,
            "currency": "PKR",
        },
    )
    assert project.status_code == 201, project.text
    return project.json()["id"]


def test_clean_project_attachment_is_visible_only_to_active_organization_role(
    file_client, verified_user_factory
):
    client, sessions, _storage = file_client
    app.state.file_scanner = CleanScanner()
    owner_email = "project-file-owner@example.com"
    owner_token = verified_user_factory(client, owner_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Project file organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)
    project_id = _create_construction_project(client, owner_token, organization_id)

    uploaded = upload(client, owner_token, organization_id=organization_id)
    assert uploaded.status_code == 201, uploaded.text
    object_id = uploaded.json()["id"]
    attached = client.post(
        f"/api/v1/me/files/{object_id}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert attached.status_code == 201, attached.text
    attachment_id = attached.json()["attachment_id"]
    assert attached.json()["scan_status"] == "clean"
    assert "object_key" not in attached.json()

    member_email = "project-file-member@example.com"
    member_token = verified_user_factory(client, member_email)
    with sessions() as db:
        member = db.scalar(select(User).where(User.email == member_email))
        assert member is not None
        db.add(Membership(
            user_id=member.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    _grant_construction_role(sessions, member_email, organization_id)
    member_headers = {"Authorization": f"Bearer {member_token}"}

    listed = client.get(
        f"/api/v1/organizations/{organization_id}/construction/projects/{project_id}/attachments",
        headers=member_headers,
    )
    assert listed.status_code == 200, listed.text
    assert [item["attachment_id"] for item in listed.json()] == [attachment_id]
    metadata = client.get(f"/api/v1/me/files/{object_id}", headers=member_headers)
    assert metadata.status_code == 200
    downloaded = client.get(
        f"/api/v1/me/files/{object_id}/content", headers=member_headers
    )
    assert downloaded.status_code == 200
    assert downloaded.content == PDF

    with sessions() as db:
        entitlement = db.scalar(
            select(UserRoleEntitlement).where(
                UserRoleEntitlement.user_id == db.scalar(
                    select(User.id).where(User.email == member_email)
                ),
                UserRoleEntitlement.role_key == "construction_provider",
                UserRoleEntitlement.organization_id == organization_id,
            )
        )
        assert entitlement is not None
        entitlement.status = "revoked"
        db.commit()
    assert client.get(
        f"/api/v1/organizations/{organization_id}/construction/projects/{project_id}/attachments",
        headers=member_headers,
    ).status_code == 403
    assert client.get(
        f"/api/v1/me/files/{object_id}/content", headers=member_headers
    ).status_code == 404

    deleted = client.delete(
        f"/api/v1/me/files/{object_id}", headers=owner_headers
    )
    assert deleted.status_code == 204
    assert client.get(
        f"/api/v1/organizations/{organization_id}/construction/projects/{project_id}/attachments",
        headers=owner_headers,
    ).json() == []


def test_project_attachments_deny_wrong_tenant_missing_role_and_non_manager(
    file_client, verified_user_factory
):
    client, sessions, _storage = file_client
    app.state.file_scanner = CleanScanner()
    owner_email = "project-file-owner-two@example.com"
    owner_token = verified_user_factory(client, owner_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Project file access organization"},
    )
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)
    project_id = _create_construction_project(client, owner_token, organization_id)

    member_email = "project-file-no-role@example.com"
    member_token = verified_user_factory(client, member_email)
    with sessions() as db:
        member = db.scalar(select(User).where(User.email == member_email))
        db.add(Membership(
            user_id=member.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    member_headers = {"Authorization": f"Bearer {member_token}"}
    route = (
        f"/api/v1/organizations/{organization_id}/construction/projects/"
        f"{project_id}/attachments"
    )
    assert client.get(route, headers=member_headers).status_code == 403

    _grant_construction_role(sessions, member_email, organization_id)
    member_file = upload(
        client, member_token, filename="member-note.pdf", organization_id=organization_id
    )
    assert member_file.status_code == 201, member_file.text
    denied_attach = client.post(
        f"/api/v1/me/files/{member_file.json()['id']}/attachments",
        headers=member_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert denied_attach.status_code == 403

    outsider_email = "project-file-outsider@example.com"
    outsider_token = verified_user_factory(client, outsider_email)
    outsider_headers = {"Authorization": f"Bearer {outsider_token}"}
    other_org = client.post(
        "/api/v1/organizations",
        headers=outsider_headers,
        json={"name": "Other project file organization"},
    )
    other_org_id = other_org.json()["id"]
    _grant_construction_role(sessions, outsider_email, other_org_id)
    assert client.get(route, headers=outsider_headers).status_code == 404


def test_project_attachment_rejects_quarantine_wrong_scope_and_unknown_resource(
    file_client, verified_user_factory
):
    client, sessions, _storage = file_client
    owner_email = "project-file-owner-three@example.com"
    owner_token = verified_user_factory(client, owner_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Project file scope organization"},
    )
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)
    project_id = _create_construction_project(client, owner_token, organization_id)

    app.state.file_scanner = None
    quarantined = upload(
        client, owner_token, filename="quarantined.pdf", organization_id=organization_id
    )
    assert quarantined.status_code == 201
    denied_quarantine = client.post(
        f"/api/v1/me/files/{quarantined.json()['id']}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert denied_quarantine.status_code == 423

    app.state.file_scanner = CleanScanner()
    user_scoped = upload(client, owner_token, filename="private.pdf")
    assert user_scoped.status_code == 201
    denied_scope = client.post(
        f"/api/v1/me/files/{user_scoped.json()['id']}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert denied_scope.status_code == 409

    unsupported = client.post(
        f"/api/v1/me/files/{user_scoped.json()['id']}/attachments",
        headers=owner_headers,
        json={"resource_type": "property_listing", "resource_id": project_id},
    )
    assert unsupported.status_code == 422

    with sessions() as db:
        assert db.scalar(select(StoredObjectAttachment)) is None

def test_upload_rejects_declared_content_length_that_differs_from_stream(
    file_client, verified_user_factory
):
    """A mismatched HTTP length must fail before an object is registered."""
    client, _sessions, _storage = file_client
    token = verified_user_factory(client, "file-length-mismatch@example.com")
    response = client.post(
        "/api/v1/me/files",
        params={"filename": "length-check.pdf"},
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Length": str(len(PDF) + 7),
        },
        content=PDF,
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Content-Length does not match the body"
    listed = client.get(
        "/api/v1/me/files",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert listed.status_code == 200
    assert listed.json() == []


def test_shared_file_access_is_revoked_when_reader_membership_is_removed(
    file_client, verified_user_factory
):
    """Removing a reader's org membership revokes access without deleting the object."""
    client, sessions, storage = file_client
    app.state.file_scanner = CleanScanner()
    owner_email = "shared-file-owner@example.com"
    reader_email = "shared-file-reader@example.com"
    owner_token = verified_user_factory(client, owner_email)
    reader_token = verified_user_factory(client, reader_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    reader_headers = {"Authorization": f"Bearer {reader_token}"}

    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Shared file revocation organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)

    with sessions() as db:
        reader = db.scalar(select(User).where(User.email == reader_email))
        assert reader is not None
        db.add(Membership(
            user_id=reader.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    _grant_construction_role(sessions, reader_email, organization_id)

    project_id = _create_construction_project(client, owner_token, organization_id)
    uploaded = upload(
        client, owner_token, filename="private-plan.pdf",
        organization_id=organization_id,
    )
    assert uploaded.status_code == 201, uploaded.text
    object_id = uploaded.json()["id"]
    assert uploaded.json()["scan_status"] == "clean"

    attached = client.post(
        f"/api/v1/me/files/{object_id}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert attached.status_code == 201, attached.text

    content_url = f"/api/v1/me/files/{object_id}/content"
    assert client.get(content_url, headers=reader_headers).status_code == 200

    with sessions() as db:
        reader = db.scalar(select(User).where(User.email == reader_email))
        stored = db.scalar(select(StoredObject).where(StoredObject.id == object_id))
        assert reader is not None and stored is not None
        object_key = stored.object_key
        db.execute(delete(Membership).where(
            Membership.user_id == reader.id,
            Membership.organization_id == organization_id,
        ))
        db.commit()

    assert client.get(content_url, headers=reader_headers).status_code == 404
    # Membership revocation must not remove the owner's underlying object.
    assert storage.exists(object_key)

def test_non_owner_cannot_detach_another_users_project_attachment(
    file_client, verified_user_factory
):
    """A project reader cannot detach an attachment owned by another user."""
    client, sessions, _storage = file_client
    app.state.file_scanner = CleanScanner()
    owner_email = "attachment-owner-detach@example.com"
    owner_token = verified_user_factory(client, owner_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Attachment detach authorization organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)
    project_id = _create_construction_project(client, owner_token, organization_id)

    uploaded = upload(client, owner_token, organization_id=organization_id)
    assert uploaded.status_code == 201, uploaded.text
    object_id = uploaded.json()["id"]
    attached = client.post(
        f"/api/v1/me/files/{object_id}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert attached.status_code == 201, attached.text
    attachment_id = attached.json()["attachment_id"]

    reader_email = "attachment-reader-detach@example.com"
    reader_token = verified_user_factory(client, reader_email)
    with sessions() as db:
        reader = db.scalar(select(User).where(User.email == reader_email))
        assert reader is not None
        db.add(Membership(
            user_id=reader.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    _grant_construction_role(sessions, reader_email, organization_id)
    reader_headers = {"Authorization": f"Bearer {reader_token}"}

    denied = client.delete(
        f"/api/v1/me/files/{object_id}/attachments/{attachment_id}",
        headers=reader_headers,
    )
    assert denied.status_code == 404

    # The denied request must not remove the shared attachment or the object.
    listing = client.get(
        f"/api/v1/organizations/{organization_id}/construction/projects/{project_id}/attachments",
        headers=owner_headers,
    )
    assert listing.status_code == 200, listing.text
    assert [item["attachment_id"] for item in listing.json()] == [attachment_id]
    owner_download = client.get(
        f"/api/v1/me/files/{object_id}/content", headers=owner_headers
    )
    assert owner_download.status_code == 200
    assert owner_download.content == PDF

def test_non_owner_cannot_delete_shared_project_attachment_object(
    file_client, verified_user_factory
):
    """A project reader cannot delete the owner's stored object."""
    client, sessions, storage = file_client
    app.state.file_scanner = CleanScanner()
    owner_email = "attachment-delete-owner@example.com"
    reader_email = "attachment-delete-reader@example.com"
    owner_token = verified_user_factory(client, owner_email)
    reader_token = verified_user_factory(client, reader_email)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    reader_headers = {"Authorization": f"Bearer {reader_token}"}

    organization = client.post(
        "/api/v1/organizations",
        headers=owner_headers,
        json={"name": "Shared attachment deletion organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]
    _grant_construction_role(sessions, owner_email, organization_id)

    with sessions() as db:
        reader = db.scalar(select(User).where(User.email == reader_email))
        assert reader is not None
        db.add(Membership(
            user_id=reader.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    _grant_construction_role(sessions, reader_email, organization_id)

    project_id = _create_construction_project(client, owner_token, organization_id)
    uploaded = upload(client, owner_token, organization_id=organization_id)
    assert uploaded.status_code == 201, uploaded.text
    object_id = uploaded.json()["id"]
    attached = client.post(
        f"/api/v1/me/files/{object_id}/attachments",
        headers=owner_headers,
        json={"resource_type": "construction_project", "resource_id": project_id},
    )
    assert attached.status_code == 201, attached.text

    with sessions() as db:
        stored = db.scalar(select(StoredObject).where(StoredObject.id == object_id))
        assert stored is not None
        object_key = stored.object_key

    denied = client.delete(f"/api/v1/me/files/{object_id}", headers=reader_headers)
    assert denied.status_code == 404

    assert storage.exists(object_key)
    owner_download = client.get(
        f"/api/v1/me/files/{object_id}/content", headers=owner_headers
    )
    assert owner_download.status_code == 200
    assert owner_download.content == PDF
