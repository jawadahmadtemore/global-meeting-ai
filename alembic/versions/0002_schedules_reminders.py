"""v1.1: scheduled meetings + action item reminder fields"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "scheduled_meetings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("platform", sa.String(32)),
        sa.Column("meeting_url", sa.Text),
        sa.Column("title", sa.String(256), server_default="Scheduled meeting"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), index=True),
        sa.Column("consent_confirmed", sa.Boolean, server_default=sa.false()),
        sa.Column("status", sa.String(32), server_default="pending", index=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("error_message", sa.Text, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.add_column("action_items", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("action_items", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_action_items_deadline_at", "action_items", ["deadline_at"])


def downgrade():
    op.drop_index("ix_action_items_deadline_at", table_name="action_items")
    op.drop_column("action_items", "reminded_at")
    op.drop_column("action_items", "deadline_at")
    op.drop_table("scheduled_meetings")
