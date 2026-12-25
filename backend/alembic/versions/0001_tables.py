"""tables

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE entity_ids")
    op.create_table(
        "error_note",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("route", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_error_note")),
    )
    op.create_table(
        "job",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state", sa.Enum("waiting", "running", "done", "failed", name="jobstate", native_enum=False, length=20), nullable=False),
        sa.Column("tries", sa.BigInteger(), nullable=False),
        sa.Column("run_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.CheckConstraint("state IN ('waiting', 'running', 'done', 'failed')", name=op.f("ck_job_state_known")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
    )
    op.create_index("ix_job_waiting", "job", ["run_at"], unique=False, postgresql_where="state = 'waiting'")
    op.create_index("ix_job_workspace_id", "job", ["workspace_id"], unique=False)
    op.create_table(
        "payment_message",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("payment_id", sa.BigInteger(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_message")),
        sa.UniqueConstraint("provider", "event_id", name=op.f("uq_payment_message_provider_event_id")),
    )
    op.create_index("ix_payment_message_payment", "payment_message", ["workspace_id", "payment_id"], unique=False)
    op.create_table(
        "proof_run",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("scenario", sa.Text(), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("milliseconds", sa.BigInteger(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proof_run")),
    )
    op.create_table(
        "rate_hit",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("visitor", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rate_hit")),
    )
    op.create_index("ix_rate_hit_who", "rate_hit", ["action", "visitor", "at"], unique=False)
    op.create_table(
        "simulator_page",
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("payment_status", sa.Text(), nullable=False),
        sa.Column("refunded_cents", sa.BigInteger(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("success_url", sa.Text(), nullable=False),
        sa.Column("cancel_url", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("reference", name=op.f("pk_simulator_page")),
        sa.UniqueConstraint("request_key", name=op.f("uq_simulator_page_request_key")),
    )
    op.create_table(
        "system_note",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("key <> ''", name=op.f("ck_system_note_key")),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_system_note")),
    )
    op.create_table(
        "workspace",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Enum("demo", "visitor", "proof", "company", name="workspacekind", native_enum=False, length=20), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("built_for", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("visitor", sa.Text(), nullable=False),
        sa.Column("clock_shift", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("kind IN ('demo', 'visitor', 'proof', 'company')", name=op.f("ck_workspace_kind_known")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace")),
    )
    op.create_index("ix_workspace_kind_ends_at", "workspace", ["kind", "ends_at"], unique=False)
    op.create_index("uq_workspace_current", "workspace", ["is_current"], unique=True, postgresql_where=sa.text("is_current"))
    op.create_table(
        "assistant_call",
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=10, scale=5), nullable=False),
        sa.Column("milliseconds", sa.BigInteger(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_assistant_call_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_assistant_call")),
    )
    op.create_index("ix_assistant_call_created_at", "assistant_call", ["workspace_id", "created_at"], unique=False)
    op.create_table(
        "counter",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("value", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_counter_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_counter")),
        sa.UniqueConstraint("workspace_id", "name", name=op.f("uq_counter_workspace_id_name")),
    )
    op.create_table(
        "customer",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("company_name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_customer_email_lower")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_customer_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_customer")),
        sa.UniqueConstraint("workspace_id", "email", name=op.f("uq_customer_workspace_id_email")),
    )
    op.create_table(
        "driving_time",
        sa.Column("start", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("minutes", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_driving_time_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_driving_time")),
        sa.UniqueConstraint("workspace_id", "start", "goal", name=op.f("uq_driving_time_workspace_id_start_goal")),
    )
    op.create_table(
        "event_idea",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_event_idea_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_event_idea")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_event_idea_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "slug", name=op.f("uq_event_idea_workspace_id_slug")),
    )
    op.create_table(
        "guide_article",
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("words", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed("setweight(to_tsvector('english', title || ' ' || words), 'A') || setweight(to_tsvector('english', body), 'B')", persisted=True),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_guide_article_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_guide_article")),
        sa.UniqueConstraint("workspace_id", "slug", name=op.f("uq_guide_article_workspace_id_slug")),
    )
    op.create_index("ix_guide_article_search", "guide_article", ["search"], unique=False, postgresql_using="gin")
    op.create_table(
        "item_group",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_item_group_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_item_group")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_item_group_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "slug", name=op.f("uq_item_group_workspace_id_slug")),
    )
    op.create_table(
        "login_session",
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("is_proven", sa.Boolean(), nullable=False),
        sa.Column("bookings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tour", sa.BigInteger(), nullable=True),
        sa.Column("csrf_token", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_login_session_workspace_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_login_session")),
    )
    op.create_index("ix_login_session_workspace_id", "login_session", ["workspace_id"], unique=False)
    op.create_table(
        "member",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("role", sa.Enum("owner", "office", "crew", name="memberrole", native_enum=False, length=20), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("role IN ('owner', 'office', 'crew')", name=op.f("ck_member_role_known")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_member_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_member")),
        sa.UniqueConstraint("workspace_id", "email", name=op.f("uq_member_workspace_id_email")),
    )
    op.create_table(
        "old_address",
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_old_address_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_old_address")),
        sa.UniqueConstraint("workspace_id", "path", name=op.f("uq_old_address_workspace_id_path")),
    )
    op.create_table(
        "page_text",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("published", sa.Text(), nullable=True),
        sa.Column("draft", sa.Text(), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_page_text_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_page_text")),
        sa.UniqueConstraint("workspace_id", "key", name=op.f("uq_page_text_workspace_id_key")),
    )
    op.create_table(
        "plan",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_plan_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_plan")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_plan_workspace_id_code")),
    )
    op.create_index("ix_plan_code", "plan", ["code"], unique=False)
    op.create_table(
        "price_rule",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("help", sa.Text(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("value >= 0", name=op.f("ck_price_rule_value")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_price_rule_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_price_rule")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_price_rule_workspace_id_code")),
    )
    op.create_table(
        "request_key",
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_request_key_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_request_key")),
        sa.UniqueConstraint("workspace_id", "action", "key", name=op.f("uq_request_key_workspace_id_action_key")),
    )
    op.create_table(
        "setting",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_setting_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_setting")),
        sa.UniqueConstraint("workspace_id", "key", name=op.f("uq_setting_workspace_id_key")),
    )
    op.create_table(
        "sign_in_link",
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.Enum("portal", "invite", name="linkpurpose", native_enum=False, length=20), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("purpose IN ('portal', 'invite')", name=op.f("ck_sign_in_link_purpose_known")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_sign_in_link_workspace_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_sign_in_link")),
    )
    op.create_index("ix_sign_in_link_workspace_id", "sign_in_link", ["workspace_id"], unique=False)
    op.create_table(
        "stored_file",
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("audience", sa.Text(), nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_stored_file_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_stored_file")),
    )
    op.create_index("ix_stored_file_order", "stored_file", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "truck",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("volume_cuft", sa.BigInteger(), nullable=False),
        sa.Column("weight_lb", sa.BigInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("volume_cuft > 0 AND weight_lb > 0", name=op.f("ck_truck_size")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_truck_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_truck")),
        sa.UniqueConstraint("workspace_id", "name", name=op.f("uq_truck_workspace_id_name")),
    )
    op.create_table(
        "zone",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("zips", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("drive_minutes", sa.BigInteger(), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("price >= 0", name=op.f("ck_zone_price")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_zone_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_zone")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_zone_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "slug", name=op.f("uq_zone_workspace_id_slug")),
    )
    op.create_table(
        "activity",
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("old", sa.Text(), nullable=False),
        sa.Column("new", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_activity_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_activity_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_activity")),
    )
    op.create_index("ix_activity_at", "activity", ["workspace_id", "at"], unique=False)
    op.create_index("ix_activity_subject", "activity", ["workspace_id", "subject", "subject_id"], unique=False)
    op.create_table(
        "import_batch",
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_import_batch_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_import_batch_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_import_batch")),
    )
    op.create_table(
        "item",
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("included", sa.Text(), nullable=False),
        sa.Column("size_text", sa.Text(), nullable=False),
        sa.Column("width_ft", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("depth_ft", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("height_ft", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("weight_lb", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("volume_cuft", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("setup_included", sa.Boolean(), nullable=False),
        sa.Column("setup_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("setup_minutes", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("replace_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cleaning_days", sa.BigInteger(), nullable=False),
        sa.Column("owned", sa.BigInteger(), nullable=False),
        sa.Column("guests_per_piece", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("need_text", sa.Text(), nullable=False),
        sa.Column("substitutes", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("paper_model", sa.Text(), nullable=False),
        sa.Column("picture_id", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("owned >= 0 AND cleaning_days >= 0 AND setup_minutes >= 0", name=op.f("ck_item_numbers")),
        sa.CheckConstraint("price >= 0 AND setup_price >= 0 AND replace_price >= 0", name=op.f("ck_item_prices")),
        sa.CheckConstraint("weight_lb >= 0 AND volume_cuft >= 0", name=op.f("ck_item_load")),
        sa.ForeignKeyConstraint(["workspace_id", "group_id"], ["item_group.workspace_id", "item_group.id"], name=op.f("fk_item_workspace_id_group_id")),
        sa.ForeignKeyConstraint(["workspace_id", "picture_id"], ["stored_file.workspace_id", "stored_file.id"], name=op.f("fk_item_workspace_id_picture_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_item_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_item")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_item_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "slug", name=op.f("uq_item_workspace_id_slug")),
    )
    op.create_table(
        "orders",
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column(
            "state",
            sa.Enum("quote", "held", "booked", "delivered", "picked_up", "closed", "expired", "cancelled", name="orderstate", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("event_kind", sa.Text(), nullable=False),
        sa.Column("guests", sa.BigInteger(), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("delivery_day", sa.Date(), nullable=False),
        sa.Column("pickup_day", sa.Date(), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("plan_id", sa.BigInteger(), nullable=True),
        sa.Column("zone_id", sa.BigInteger(), nullable=True),
        sa.Column("zip", sa.Text(), nullable=False),
        sa.Column("contact", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("ground", sa.Text(), nullable=False),
        sa.Column("place", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("terms", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("discount_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("discount_reason", sa.Text(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("needs_person", sa.Text(), nullable=False),
        sa.Column("quote_ends_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("booked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint(
            "state IN ('quote', 'held', 'booked', 'delivered', 'picked_up', 'closed', 'expired', 'cancelled')", name=op.f("ck_orders_state_known")
        ),
        sa.CheckConstraint("delivery_day <= event_date AND event_date <= pickup_day", name=op.f("ck_orders_days_in_order")),
        sa.CheckConstraint("discount_percent BETWEEN 0 AND 100", name=op.f("ck_orders_discount")),
        sa.ForeignKeyConstraint(["workspace_id", "customer_id"], ["customer.workspace_id", "customer.id"], name=op.f("fk_orders_workspace_id_customer_id")),
        sa.ForeignKeyConstraint(["workspace_id", "plan_id"], ["plan.workspace_id", "plan.id"], name=op.f("fk_orders_workspace_id_plan_id")),
        sa.ForeignKeyConstraint(["workspace_id", "zone_id"], ["zone.workspace_id", "zone.id"], name=op.f("fk_orders_workspace_id_zone_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_orders_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_orders")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_orders_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "number", name=op.f("uq_orders_workspace_id_number")),
    )
    op.create_index("ix_orders_customer_id", "orders", ["workspace_id", "customer_id"], unique=False)
    op.create_index("ix_orders_state_event_date", "orders", ["workspace_id", "state", "event_date"], unique=False)
    op.create_index("uq_orders_one_open_per_plan", "orders", ["workspace_id", "plan_id"], unique=True, postgresql_where=sa.text("state IN ('quote', 'held')"))
    op.create_table(
        "page_text_version",
        sa.Column("page_text_id", sa.BigInteger(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_page_text_version_workspace_id_member_id")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "page_text_id"], ["page_text.workspace_id", "page_text.id"], name=op.f("fk_page_text_version_workspace_id_page_text_id")
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_page_text_version_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_page_text_version")),
    )
    op.create_index("ix_page_text_version_text", "page_text_version", ["workspace_id", "page_text_id"], unique=False)
    op.create_table(
        "trip",
        sa.Column("truck_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("start_minute", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "truck_id"], ["truck.workspace_id", "truck.id"], name=op.f("fk_trip_workspace_id_truck_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_trip_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_trip")),
        sa.UniqueConstraint("workspace_id", "truck_id", "day", name=op.f("uq_trip_workspace_id_truck_id_day")),
    )
    op.create_table(
        "change_request",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("old_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("new_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_change_request_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_change_request_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_change_request_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_change_request")),
    )
    op.create_index("ix_change_request_order", "change_request", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "contract",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("file_id", sa.BigInteger(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("signer", sa.Text(), nullable=False),
        sa.Column("signature", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "file_id"], ["stored_file.workspace_id", "stored_file.id"], name=op.f("fk_contract_workspace_id_file_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_contract_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_contract_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_contract")),
        sa.UniqueConstraint("workspace_id", "order_id", "version", name=op.f("uq_contract_workspace_id_order_id_version")),
    )
    op.create_table(
        "email",
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("to_name", sa.Text(), nullable=False),
        sa.Column("to_address", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("text_body", sa.Text(), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False),
        sa.Column("state", sa.Enum("waiting", "sent", "failed", name="emailstate", native_enum=False, length=20), nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("state IN ('waiting', 'sent', 'failed')", name=op.f("ck_email_state_known")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_email_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_email_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_email")),
    )
    op.create_index("ix_email_created_at", "email", ["workspace_id", "created_at"], unique=False)
    op.create_table(
        "hold",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Enum("checkout", "office", name="holdkind", native_enum=False, length=20), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_by", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("kind IN ('checkout', 'office')", name=op.f("ck_hold_kind_known")),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_hold_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_hold_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_hold_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_hold")),
    )
    op.create_index("ix_hold_open_until", "hold", ["workspace_id", "until"], unique=False, postgresql_where=sa.text("ended_at IS NULL"))
    op.create_index("uq_hold_one_open", "hold", ["workspace_id", "order_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))
    op.create_table(
        "import_row",
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("cells", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("problems", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "batch_id"], ["import_batch.workspace_id", "import_batch.id"], name=op.f("fk_import_row_workspace_id_batch_id")
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_import_row_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_import_row")),
    )
    op.create_index("ix_import_row_batch", "import_row", ["workspace_id", "batch_id", "number"], unique=False)
    op.create_table(
        "inquiry",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state", sa.Enum("new", "quoted", "answered", "closed", name="inquirystate", native_enum=False, length=20), nullable=False),
        sa.Column("draft_state", sa.Text(), nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("answered_by", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("state IN ('new', 'quoted', 'answered', 'closed')", name=op.f("ck_inquiry_state_known")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_inquiry_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_inquiry_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_inquiry")),
    )
    op.create_index("ix_inquiry_state", "inquiry", ["workspace_id", "state", "received_at"], unique=False)
    op.create_table(
        "order_line",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=True),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rule", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_order_line_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_order_line_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_order_line_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_order_line")),
    )
    op.create_index("ix_order_line_item", "order_line", ["workspace_id", "item_id"], unique=False)
    op.create_index("ix_order_line_order", "order_line", ["workspace_id", "order_id", "version"], unique=False)
    op.create_table(
        "order_version",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("price", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_order_version_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_order_version_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_order_version_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_order_version")),
        sa.UniqueConstraint("workspace_id", "order_id", "number", name=op.f("uq_order_version_workspace_id_order_id_number")),
    )
    op.create_table(
        "payment",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("state", sa.Enum("open", "paid", "declined", "expired", name="paymentstate", native_enum=False, length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("state IN ('open', 'paid', 'declined', 'expired')", name=op.f("ck_payment_state_known")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payment_amount")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_payment_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_payment_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_payment")),
        sa.UniqueConstraint("workspace_id", "provider", "reference", name=op.f("uq_payment_workspace_id_provider_reference")),
    )
    op.create_index("ix_payment_order", "payment", ["workspace_id", "order_id"], unique=False)
    op.create_index("uq_payment_one_open", "payment", ["workspace_id", "order_id"], unique=True, postgresql_where="state = 'open'")
    op.create_table(
        "refusal",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("wanted", sa.BigInteger(), nullable=False),
        sa.Column("free", sa.BigInteger(), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_refusal_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_refusal_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_refusal")),
    )
    op.create_index("ix_refusal_item", "refusal", ["workspace_id", "item_id"], unique=False)
    op.create_table(
        "reservation",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("state", sa.Enum("held", "booked", "released", name="reservationstate", native_enum=False, length=20), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("state IN ('held', 'booked', 'released')", name=op.f("ck_reservation_state_known")),
        sa.CheckConstraint("quantity > 0 AND first_day <= last_day", name=op.f("ck_reservation_sensible")),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_reservation_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_reservation_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_reservation_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_reservation")),
    )
    op.create_index("ix_reservation_item_days", "reservation", ["workspace_id", "item_id", "first_day", "last_day"], unique=False)
    op.create_index("ix_reservation_order", "reservation", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "return_count",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("sent", sa.BigInteger(), nullable=False),
        sa.Column("back", sa.BigInteger(), nullable=False),
        sa.Column("damaged", sa.BigInteger(), nullable=False),
        sa.Column("missing", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("counted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("back >= 0 AND damaged >= 0 AND missing >= 0 AND back + missing = sent AND damaged <= back", name=op.f("ck_return_count_adds_up")),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_return_count_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_return_count_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_return_count_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_return_count_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_return_count")),
        sa.UniqueConstraint("workspace_id", "order_id", "item_id", name=op.f("uq_return_count_workspace_id_order_id_item_id")),
    )
    op.create_table(
        "stock_change",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Enum("owned", "repair", "partner", name="stockchangekind", native_enum=False, length=20), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=True),
        sa.Column("last_day", sa.Date(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("kind IN ('owned', 'repair', 'partner')", name=op.f("ck_stock_change_kind_known")),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_stock_change_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_stock_change_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_stock_change_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_stock_change")),
    )
    op.create_index("ix_stock_change_item", "stock_change", ["workspace_id", "item_id"], unique=False)
    op.create_table(
        "stock_day",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("owned", sa.BigInteger(), nullable=False),
        sa.Column("held", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("booked", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("repair", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("partner", sa.BigInteger(), server_default="0", nullable=False),
        sa.CheckConstraint("held + booked + repair <= owned + partner", name=op.f("ck_stock_day_never_more_than_owned")),
        sa.CheckConstraint("held >= 0 AND booked >= 0 AND repair >= 0 AND partner >= 0", name=op.f("ck_stock_day_no_negative")),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_stock_day_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_stock_day_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "item_id", "day", name=op.f("pk_stock_day")),
    )
    op.create_table(
        "stop",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Enum("delivery", "pickup", name="stopkind", native_enum=False, length=20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("trip_id", sa.BigInteger(), nullable=True),
        sa.Column("position", sa.BigInteger(), nullable=False),
        sa.Column("window_start", sa.BigInteger(), nullable=False),
        sa.Column("window_end", sa.BigInteger(), nullable=False),
        sa.Column("is_exact", sa.Boolean(), nullable=False),
        sa.Column(
            "state",
            sa.Enum("planned", "loaded", "on_the_way", "arrived", "work_done", "done", "cancelled", name="stopstate", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("checked", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("earlier_crew", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signed_by", sa.Text(), nullable=False),
        sa.Column("signature", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("kind IN ('delivery', 'pickup')", name=op.f("ck_stop_kind_known")),
        sa.CheckConstraint("state IN ('planned', 'loaded', 'on_the_way', 'arrived', 'work_done', 'done', 'cancelled')", name=op.f("ck_stop_state_known")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_stop_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "trip_id"], ["trip.workspace_id", "trip.id"], name=op.f("fk_stop_workspace_id_trip_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_stop_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_stop")),
        sa.UniqueConstraint("workspace_id", "order_id", "kind", name=op.f("uq_stop_workspace_id_order_id_kind")),
    )
    op.create_index("ix_stop_day", "stop", ["workspace_id", "day"], unique=False)
    op.create_index("ix_stop_trip", "stop", ["workspace_id", "trip_id"], unique=False)
    op.create_table(
        "thread_message",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_thread_message_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_thread_message_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_thread_message_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_thread_message")),
    )
    op.create_index("ix_thread_message_order", "thread_message", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "trip_crew",
        sa.Column("trip_id", sa.BigInteger(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_trip_crew_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "trip_id"], ["trip.workspace_id", "trip.id"], name=op.f("fk_trip_crew_workspace_id_trip_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_trip_crew_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_trip_crew")),
        sa.UniqueConstraint("workspace_id", "trip_id", "member_id", name=op.f("uq_trip_crew_workspace_id_trip_id_member_id")),
    )
    op.create_table(
        "crew_action",
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("stop_id", sa.BigInteger(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("happened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_crew_action_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "stop_id"], ["stop.workspace_id", "stop.id"], name=op.f("fk_crew_action_workspace_id_stop_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_crew_action_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_crew_action")),
        sa.UniqueConstraint("workspace_id", "key", name="uq_crew_action_key"),
    )
    op.create_index("ix_crew_action_stop", "crew_action", ["workspace_id", "stop_id"], unique=False)
    op.create_table(
        "draft",
        sa.Column("inquiry_id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("facts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("wishes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("unknown_wishes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("thrown_away", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reply", sa.Text(), nullable=False),
        sa.Column("corrections", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "inquiry_id"], ["inquiry.workspace_id", "inquiry.id"], name=op.f("fk_draft_workspace_id_inquiry_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_draft_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_draft")),
    )
    op.create_index("ix_draft_inquiry", "draft", ["workspace_id", "inquiry_id"], unique=False)
    op.create_table(
        "ledger_entry",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Enum("charge", "payment", "refund", "fee", "correction", name="entrykind", native_enum=False, length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("provider_ref", sa.Text(), nullable=True),
        sa.Column("payment_id", sa.BigInteger(), nullable=True),
        sa.Column("corrects_id", sa.BigInteger(), nullable=True),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint(
            "(kind IN ('charge', 'refund', 'fee') AND amount > 0) OR (kind = 'payment' AND amount < 0) OR kind = 'correction'",
            name=op.f("ck_ledger_entry_sign"),
        ),
        sa.CheckConstraint("kind <> 'correction' OR corrects_id IS NOT NULL", name=op.f("ck_ledger_entry_correction_names_entry")),
        sa.CheckConstraint("kind IN ('charge', 'payment', 'refund', 'fee', 'correction')", name=op.f("ck_ledger_entry_kind_known")),
        sa.CheckConstraint("amount <> 0", name=op.f("ck_ledger_entry_amount_not_zero")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "corrects_id"], ["ledger_entry.workspace_id", "ledger_entry.id"], name=op.f("fk_ledger_entry_workspace_id_corrects_id")
        ),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_ledger_entry_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_ledger_entry_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "payment_id"], ["payment.workspace_id", "payment.id"], name=op.f("fk_ledger_entry_workspace_id_payment_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_ledger_entry_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_ledger_entry")),
        sa.UniqueConstraint("workspace_id", "provider_ref", name="uq_ledger_entry_provider_ref"),
    )
    op.create_index("ix_ledger_entry_created_at", "ledger_entry", ["workspace_id", "created_at"], unique=False)
    op.create_index("ix_ledger_entry_order", "ledger_entry", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "open_point",
        sa.Column("order_id", sa.BigInteger(), nullable=True),
        sa.Column("stop_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("solved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("solved_by", sa.BigInteger(), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_open_point_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "solved_by"], ["member.workspace_id", "member.id"], name=op.f("fk_open_point_workspace_id_solved_by")),
        sa.ForeignKeyConstraint(["workspace_id", "stop_id"], ["stop.workspace_id", "stop.id"], name=op.f("fk_open_point_workspace_id_stop_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_open_point_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_open_point")),
    )
    op.create_index("ix_open_point_open", "open_point", ["workspace_id", "solved_at"], unique=False)
    op.create_table(
        "photo",
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("stop_id", sa.BigInteger(), nullable=True),
        sa.Column("file_id", sa.BigInteger(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "file_id"], ["stored_file.workspace_id", "stored_file.id"], name=op.f("fk_photo_workspace_id_file_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_photo_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "stop_id"], ["stop.workspace_id", "stop.id"], name=op.f("fk_photo_workspace_id_stop_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_photo_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_photo")),
        sa.UniqueConstraint("workspace_id", "key", name=op.f("uq_photo_workspace_id_key")),
    )
    op.create_index("ix_photo_order", "photo", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "question",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("articles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("inquiry_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "inquiry_id"], ["inquiry.workspace_id", "inquiry.id"], name=op.f("fk_question_workspace_id_inquiry_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_question_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_question")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_question_workspace_id_code")),
    )
    op.create_index("ix_question_state", "question", ["workspace_id", "state"], unique=False)
    op.create_table(
        "refund",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("payment_id", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_refund_amount")),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_refund_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_refund_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "payment_id"], ["payment.workspace_id", "payment.id"], name=op.f("fk_refund_workspace_id_payment_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_refund_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_refund")),
    )
    op.create_index("ix_refund_order", "refund", ["workspace_id", "order_id"], unique=False)
    op.create_table(
        "damage",
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("repair_days", sa.BigInteger(), nullable=False),
        sa.Column("photo_id", sa.BigInteger(), nullable=True),
        sa.Column("state", sa.Enum("found", "asked", "answered", "charged", "dropped", name="damagestate", native_enum=False, length=20), nullable=False),
        sa.Column("customer_note", sa.Text(), nullable=False),
        sa.Column("customer_agrees", sa.Boolean(), nullable=True),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), server_default=sa.text("nextval('entity_ids')"), autoincrement=False, nullable=False),
        sa.CheckConstraint("state IN ('found', 'asked', 'answered', 'charged', 'dropped')", name=op.f("ck_damage_state_known")),
        sa.CheckConstraint("quantity > 0 AND amount >= 0 AND repair_days >= 0", name=op.f("ck_damage_numbers")),
        sa.ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"], name=op.f("fk_damage_workspace_id_item_id")),
        sa.ForeignKeyConstraint(["workspace_id", "member_id"], ["member.workspace_id", "member.id"], name=op.f("fk_damage_workspace_id_member_id")),
        sa.ForeignKeyConstraint(["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"], name=op.f("fk_damage_workspace_id_order_id")),
        sa.ForeignKeyConstraint(["workspace_id", "photo_id"], ["photo.workspace_id", "photo.id"], name=op.f("fk_damage_workspace_id_photo_id")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name=op.f("fk_damage_workspace_id")),
        sa.PrimaryKeyConstraint("workspace_id", "id", name=op.f("pk_damage")),
    )
    op.create_index("ix_damage_order", "damage", ["workspace_id", "order_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_damage_order", table_name="damage")
    op.drop_table("damage")
    op.drop_index("ix_refund_order", table_name="refund")
    op.drop_table("refund")
    op.drop_index("ix_question_state", table_name="question")
    op.drop_table("question")
    op.drop_index("ix_photo_order", table_name="photo")
    op.drop_table("photo")
    op.drop_index("ix_open_point_open", table_name="open_point")
    op.drop_table("open_point")
    op.drop_index("ix_ledger_entry_order", table_name="ledger_entry")
    op.drop_index("ix_ledger_entry_created_at", table_name="ledger_entry")
    op.drop_table("ledger_entry")
    op.drop_index("ix_draft_inquiry", table_name="draft")
    op.drop_table("draft")
    op.drop_index("ix_crew_action_stop", table_name="crew_action")
    op.drop_table("crew_action")
    op.drop_table("trip_crew")
    op.drop_index("ix_thread_message_order", table_name="thread_message")
    op.drop_table("thread_message")
    op.drop_index("ix_stop_trip", table_name="stop")
    op.drop_index("ix_stop_day", table_name="stop")
    op.drop_table("stop")
    op.drop_table("stock_day")
    op.drop_index("ix_stock_change_item", table_name="stock_change")
    op.drop_table("stock_change")
    op.drop_table("return_count")
    op.drop_index("ix_reservation_order", table_name="reservation")
    op.drop_index("ix_reservation_item_days", table_name="reservation")
    op.drop_table("reservation")
    op.drop_index("ix_refusal_item", table_name="refusal")
    op.drop_table("refusal")
    op.drop_index("uq_payment_one_open", table_name="payment", postgresql_where="state = 'open'")
    op.drop_index("ix_payment_order", table_name="payment")
    op.drop_table("payment")
    op.drop_table("order_version")
    op.drop_index("ix_order_line_order", table_name="order_line")
    op.drop_index("ix_order_line_item", table_name="order_line")
    op.drop_table("order_line")
    op.drop_index("ix_inquiry_state", table_name="inquiry")
    op.drop_table("inquiry")
    op.drop_index("ix_import_row_batch", table_name="import_row")
    op.drop_table("import_row")
    op.drop_index("uq_hold_one_open", table_name="hold", postgresql_where=sa.text("ended_at IS NULL"))
    op.drop_index("ix_hold_open_until", table_name="hold", postgresql_where=sa.text("ended_at IS NULL"))
    op.drop_table("hold")
    op.drop_index("ix_email_created_at", table_name="email")
    op.drop_table("email")
    op.drop_table("contract")
    op.drop_index("ix_change_request_order", table_name="change_request")
    op.drop_table("change_request")
    op.drop_table("trip")
    op.drop_index("ix_page_text_version_text", table_name="page_text_version")
    op.drop_table("page_text_version")
    op.drop_index("uq_orders_one_open_per_plan", table_name="orders", postgresql_where=sa.text("state IN ('quote', 'held')"))
    op.drop_index("ix_orders_state_event_date", table_name="orders")
    op.drop_index("ix_orders_customer_id", table_name="orders")
    op.drop_table("orders")
    op.drop_table("item")
    op.drop_table("import_batch")
    op.drop_index("ix_activity_subject", table_name="activity")
    op.drop_index("ix_activity_at", table_name="activity")
    op.drop_table("activity")
    op.drop_table("zone")
    op.drop_table("truck")
    op.drop_index("ix_stored_file_order", table_name="stored_file")
    op.drop_table("stored_file")
    op.drop_index("ix_sign_in_link_workspace_id", table_name="sign_in_link")
    op.drop_table("sign_in_link")
    op.drop_table("setting")
    op.drop_table("request_key")
    op.drop_table("price_rule")
    op.drop_index("ix_plan_code", table_name="plan")
    op.drop_table("plan")
    op.drop_table("page_text")
    op.drop_table("old_address")
    op.drop_table("member")
    op.drop_index("ix_login_session_workspace_id", table_name="login_session")
    op.drop_table("login_session")
    op.drop_table("item_group")
    op.drop_index("ix_guide_article_search", table_name="guide_article", postgresql_using="gin")
    op.drop_table("guide_article")
    op.drop_table("event_idea")
    op.drop_table("driving_time")
    op.drop_table("customer")
    op.drop_table("counter")
    op.drop_index("ix_assistant_call_created_at", table_name="assistant_call")
    op.drop_table("assistant_call")
    op.drop_index("uq_workspace_current", table_name="workspace", postgresql_where=sa.text("is_current"))
    op.drop_index("ix_workspace_kind_ends_at", table_name="workspace")
    op.drop_table("workspace")
    op.drop_table("system_note")
    op.drop_table("simulator_page")
    op.drop_index("ix_rate_hit_who", table_name="rate_hit")
    op.drop_table("rate_hit")
    op.drop_table("proof_run")
    op.drop_index("ix_payment_message_payment", table_name="payment_message")
    op.drop_table("payment_message")
    op.drop_index("ix_job_workspace_id", table_name="job")
    op.drop_index("ix_job_waiting", table_name="job", postgresql_where="state = 'waiting'")
    op.drop_table("job")
    op.drop_table("error_note")
    op.execute("DROP SEQUENCE entity_ids")
