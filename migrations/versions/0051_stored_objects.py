"""Add tenant-scoped, quarantine-first stored-object metadata."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0051_stored_objects"
down_revision: Union[str, None] = "0050_ai_agent_checkpoints"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stored_objects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "owner_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("object_key", sa.String(128), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("scan_status", sa.String(16), nullable=False, server_default="quarantined"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["owner_user_id", "organization_id"],
            ["memberships.user_id", "memberships.organization_id"],
            ondelete="RESTRICT",
            name="fk_stored_objects_owner_membership",
        ),
        sa.UniqueConstraint("object_key", name="uq_stored_objects_object_key"),
        sa.CheckConstraint(
            "scan_status IN ('quarantined','clean','rejected','delete_pending','deleted')",
            name="ck_stored_objects_scan_status",
        ),
        sa.CheckConstraint(
            "media_type IN ('application/pdf','image/png','image/jpeg','image/gif','image/webp','text/plain')",
            name="ck_stored_objects_media_type",
        ),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 26214400",
            name="ck_stored_objects_size",
        ),
        sa.CheckConstraint(
            "length(trim(original_filename)) > 0 AND length(original_filename) <= 255",
            name="ck_stored_objects_filename",
        ),
        sa.CheckConstraint("length(sha256) = 64", name="ck_stored_objects_sha256"),
        sa.CheckConstraint(
            "(scan_status = 'deleted' AND deleted_at IS NOT NULL) OR "
            "(scan_status <> 'deleted' AND deleted_at IS NULL)",
            name="ck_stored_objects_deleted_at",
        ),
    )
    op.create_index(
        "ix_stored_objects_owner_scope_created",
        "stored_objects",
        ["owner_user_id", "organization_id", "created_at"],
    )
    op.create_index(
        "ix_stored_objects_scan_status_created",
        "stored_objects",
        ["scan_status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_stored_objects_scan_status_created", table_name="stored_objects")
    op.drop_index("ix_stored_objects_owner_scope_created", table_name="stored_objects")
    op.drop_table("stored_objects")
