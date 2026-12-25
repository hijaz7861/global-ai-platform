"""Regression coverage for immediate file-access revocation after membership removal."""

from sqlalchemy import delete, select

from app.main import app
from app.models import Membership, StoredObject, User


class TrustedCleanScanner:
    def scan(self, content: bytes, *, media_type: str) -> str:
        assert content
        return "clean"


def test_organization_file_owner_loses_metadata_and_content_access_after_membership_revocation(
    file_client, verified_user_factory
):
    client, sessions, storage = file_client
    app.state.file_scanner = TrustedCleanScanner()
    email = "revoked-file-owner@example.com"
    token = verified_user_factory(client, email)
    headers = {"Authorization": f"Bearer {token}"}

    organization = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Revocation boundary organization"},
    )
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["id"]

    uploaded = client.post(
        "/api/v1/me/files",
        params={"filename": "private-plan.pdf", "organization_id": organization_id},
        headers={**headers, "Content-Type": "application/pdf"},
        content=b"%PDF-1.7\\nprivate test plan\\n",
    )
    assert uploaded.status_code == 201, uploaded.text
    object_id = uploaded.json()["id"]
    assert uploaded.json()["scan_status"] == "clean"

    with sessions() as db:
        user = db.scalar(select(User).where(User.email == email))
        stored = db.scalar(select(StoredObject).where(StoredObject.id == object_id))
        assert user is not None and stored is not None
        object_key = stored.object_key
        db.execute(
            delete(Membership).where(
                Membership.user_id == user.id,
                Membership.organization_id == organization_id,
            )
        )
        db.commit()

    metadata = client.get(f"/api/v1/me/files/{object_id}", headers=headers)
    content_response = client.get(
        f"/api/v1/me/files/{object_id}/content", headers=headers
    )
    assert metadata.status_code == 404
    assert content_response.status_code == 404
    # Revoking access must not silently delete the underlying object.
    assert storage.exists(object_key)
