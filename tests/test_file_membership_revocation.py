"""Regression coverage for access revocation on shared organization files."""

from sqlalchemy import delete, select

from app.main import app
from app.models import Membership, StoredObject, User, UserRoleEntitlement, utc_now


class TrustedCleanScanner:
    def scan(self, content: bytes, *, media_type: str) -> str:
        assert content
        return "clean"


def _grant_role(sessions, email: str, organization_id: str) -> None:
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


def test_shared_file_access_is_revoked_when_reader_membership_is_removed(
    file_client, verified_user_factory
):
    client, sessions, storage = file_client
    app.state.file_scanner = TrustedCleanScanner()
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
    _grant_role(sessions, owner_email, organization_id)

    with sessions() as db:
        reader = db.scalar(select(User).where(User.email == reader_email))
        assert reader is not None
        db.add(Membership(
            user_id=reader.id, organization_id=organization_id, role="member"
        ))
        db.commit()
    _grant_role(sessions, reader_email, organization_id)

    created_client = client.post(
        f"/api/v1/organizations/{organization_id}/construction/clients",
        headers=owner_headers,
        json={"display_name": "Shared attachment client", "city": "Mianwali"},
    )
    assert created_client.status_code == 201, created_client.text
    project = client.post(
        f"/api/v1/organizations/{organization_id}/construction/projects",
        headers=owner_headers,
        json={
            "client_id": created_client.json()["id"],
            "title": "Shared attachment project",
            "work_type": "grey_structure",
            "contract_type": "labour_material",
            "contract_amount_minor": 250000,
            "currency": "PKR",
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    uploaded = client.post(
        "/api/v1/me/files",
        params={"filename": "private-plan.pdf", "organization_id": organization_id},
        headers={**owner_headers, "Content-Type": "application/pdf"},
        content=b"%PDF-1.7\\nprivate test plan\\n",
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
    before_revocation = client.get(content_url, headers=reader_headers)
    assert before_revocation.status_code == 200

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

    after_revocation = client.get(content_url, headers=reader_headers)
    assert after_revocation.status_code == 404
    # Revoking a reader must not delete the owner's underlying object.
    assert storage.exists(object_key)
