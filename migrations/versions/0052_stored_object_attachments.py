"""Add tenant-bound construction file attachment links."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0052_stored_object_attachments"
down_revision: Union[str, None] = "0051_stored_objects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stored_object_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "object_id",
            sa.String(36),
            sa.ForeignKey("stored_objects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.String(36), nullable=False),
        sa.Column("attached_by_user_id", sa.String(36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["attached_by_user_id", "organization_id"],
            ["memberships.user_id", "memberships.organization_id"],
            ondelete="CASCADE",
            name="fk_stored_object_attachments_member",
        ),
        sa.UniqueConstraint(
            "object_id",
            "resource_type",
            "resource_id",
            name="uq_stored_object_attachments_object_resource",
        ),
        sa.CheckConstraint(
            "resource_type IN ('construction_project','construction_boq_item')",
            name="ck_stored_object_attachments_resource_type",
        ),
    )
    op.create_index(
        "ix_stored_object_attachments_org_resource",
        "stored_object_attachments",
        ["organization_id", "resource_type", "resource_id"],
    )
    op.create_index(
        "ix_stored_object_attachments_object",
        "stored_object_attachments",
        ["object_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_stored_object_attachments_object",
        table_name="stored_object_attachments",
    )
    op.drop_index(
        "ix_stored_object_attachments_org_resource",
        table_name="stored_object_attachments",
    )
    op.drop_table("stored_object_attachments")
