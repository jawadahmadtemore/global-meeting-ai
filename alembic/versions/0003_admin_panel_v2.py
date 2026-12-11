"""v2.0: admin panel, RBAC, plans, usage, settings, backup, webhook dedupe"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

def _add(table, col):
    with op.batch_alter_table(table) as b:
        b.add_column(col)

def upgrade():
    # subscription plans first (users.plan_id FK)
    op.create_table("subscription_plans",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), unique=True, index=True),
        sa.Column("meetings_per_month", sa.Integer, server_default="10"),
        sa.Column("minutes_per_month", sa.Integer, server_default="300"),
        sa.Column("price_usd", sa.Float, server_default="0"),
        sa.Column("is_active", sa.Boolean, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True)))
    for name, m, mins in [("free",10,300),("basic",50,1500),("professional",200,6000),("enterprise",100000,1000000)]:
        op.execute(sa.text("INSERT INTO subscription_plans (name,meetings_per_month,minutes_per_month,price_usd,is_active) "
                           f"VALUES ('{name}',{m},{mins},0,true)"))
    _add("users", sa.Column("status", sa.String(32), server_default="active"))
    _add("users", sa.Column("role", sa.String(32), server_default="user"))
    _add("users", sa.Column("plan_id", sa.Integer, sa.ForeignKey("subscription_plans.id", ondelete="SET NULL", name="fk_users_plan_id"), nullable=True))
    _add("users", sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_status", "users", ["status"])
    op.create_index("ix_users_created_at", "users", ["created_at"])
    _add("meetings", sa.Column("duration_minutes", sa.Float, server_default="0"))
    _add("meetings", sa.Column("final_report_sent_at", sa.DateTime(timezone=True), nullable=True))
    _add("summaries", sa.Column("extra_json", sa.Text, server_default="{}"))
    _add("audit_logs", sa.Column("actor", sa.String(128), server_default=""))
    _add("audit_logs", sa.Column("ip", sa.String(64), server_default=""))
    op.create_index("ix_audit_logs_actor", "audit_logs", ["actor"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_table("admins",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(128), unique=True, index=True),
        sa.Column("password_hash", sa.Text),
        sa.Column("role", sa.String(32), server_default="analyst", index=True),
        sa.Column("is_active", sa.Boolean, server_default=sa.true()),
        sa.Column("failed_logins", sa.Integer, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)))
    op.create_table("api_usage",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("provider", sa.String(32), index=True),
        sa.Column("model", sa.String(128), server_default=""),
        sa.Column("kind", sa.String(32), server_default="analysis", index=True),
        sa.Column("minutes", sa.Float, server_default="0"),
        sa.Column("tokens", sa.Integer, server_default="0"),
        sa.Column("cost_usd", sa.Float, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True))
    op.create_table("notifications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("kind", sa.String(64), server_default="info", index=True),
        sa.Column("message", sa.Text, server_default=""),
        sa.Column("is_read", sa.Boolean, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True))
    op.create_table("system_settings",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("value", sa.Text, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True)))
    for k, v in [("default_language","ps"),("auto_translate","false"),("summary_interval_minutes","5"),
                 ("max_meeting_minutes","180"),("maintenance_mode","false"),("notifications_enabled","true"),
                 ("retention_days","90"),("backup_retention_days","30")]:
        op.execute(sa.text(f"INSERT INTO system_settings (key,value) VALUES ('{k}','{v}')"))
    op.create_table("backup_metadata",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("filename", sa.String(256)),
        sa.Column("size_bytes", sa.Integer, server_default="0"),
        sa.Column("kind", sa.String(32), server_default="json_export"),
        sa.Column("created_by", sa.String(128), server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True))
    op.create_table("participants",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
        sa.Column("name", sa.String(256), server_default=""),
        sa.Column("role", sa.String(64), server_default="participant"),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table("speakers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("meeting_id", sa.Integer, sa.ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
        sa.Column("name", sa.String(256), server_default=""),
        sa.Column("label", sa.String(64), server_default=""))
    op.create_table("processed_webhook_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_key", sa.String(256), unique=True, index=True),
        sa.Column("event_type", sa.String(128), server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True))

def downgrade():
    for t in ["processed_webhook_events","speakers","participants","backup_metadata",
              "system_settings","notifications","api_usage","admins"]:
        op.drop_table(t)
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor", table_name="audit_logs")
    with op.batch_alter_table("audit_logs") as b:
        b.drop_column("ip"); b.drop_column("actor")
    with op.batch_alter_table("summaries") as b:
        b.drop_column("extra_json")
    with op.batch_alter_table("meetings") as b:
        b.drop_column("final_report_sent_at"); b.drop_column("duration_minutes")
    op.drop_index("ix_users_created_at", table_name="users")
    op.drop_index("ix_users_status", table_name="users")
    with op.batch_alter_table("users") as b:
        b.drop_column("last_active_at"); b.drop_column("plan_id")
        b.drop_column("role"); b.drop_column("status")
    op.drop_table("subscription_plans")
