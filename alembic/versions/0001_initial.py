"""initial tables"""
from alembic import op
import sqlalchemy as sa
revision = "0001"; down_revision = None; branch_labels = None; depends_on = None

def upgrade():
    op.create_table("users", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_id", sa.BigInteger, unique=True, index=True),
        sa.Column("username", sa.String(128), server_default=""), sa.Column("first_name", sa.String(128), server_default=""),
        sa.Column("language", sa.String(16), server_default="en"), sa.Column("summary_interval_minutes", sa.Integer, server_default="5"),
        sa.Column("retention_days", sa.Integer, server_default="90"), sa.Column("is_admin", sa.Boolean, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True)))
    op.create_table("meetings", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("platform", sa.String(32), index=True), sa.Column("meeting_url", sa.Text, server_default=""),
        sa.Column("title", sa.String(256), server_default="Meeting"), sa.Column("status", sa.String(32), server_default="created", index=True),
        sa.Column("provider", sa.String(32), server_default=""), sa.Column("provider_bot_id", sa.String(128), server_default="", index=True),
        sa.Column("consent_confirmed", sa.Boolean, server_default=sa.false()), sa.Column("language", sa.String(16), server_default="en"),
        sa.Column("detected_language", sa.String(16), server_default=""), sa.Column("error_message", sa.Text, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True))
    op.create_table("transcript_segments", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
        sa.Column("speaker", sa.String(128), server_default="Speaker"), sa.Column("text", sa.Text),
        sa.Column("start_seconds", sa.Float, server_default="0"), sa.Column("end_seconds", sa.Float, server_default="0"),
        sa.Column("language", sa.String(16), server_default=""))
    op.create_index("ix_seg_meeting_start", "transcript_segments", ["meeting_id", "start_seconds"])
    op.create_table("summaries", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
        sa.Column("kind", sa.String(32), server_default="final"), sa.Column("language", sa.String(16), server_default="en"),
        sa.Column("content", sa.Text, server_default=""), sa.Column("decisions_json", sa.Text, server_default="[]"),
        sa.Column("questions_json", sa.Text, server_default="[]"), sa.Column("key_points_json", sa.Text, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True)))
    op.create_table("action_items", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
        sa.Column("task", sa.Text), sa.Column("owner", sa.String(128), server_default=""),
        sa.Column("deadline", sa.String(128), server_default=""), sa.Column("done", sa.Boolean, server_default=sa.false()))
    op.create_table("audit_logs", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_id", sa.BigInteger, server_default="0", index=True),
        sa.Column("action", sa.String(128), index=True), sa.Column("detail", sa.Text, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True)))

def downgrade():
    for t in ("audit_logs","action_items","summaries","transcript_segments","meetings","users"):
        op.drop_table(t)
