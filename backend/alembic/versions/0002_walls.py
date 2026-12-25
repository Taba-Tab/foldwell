"""rights, row level security, the fixed ledger and the copy of a company

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: None = None
depends_on: None = None

# Tables that belong to a company, ordered so that every table comes after the tables it links to.
COMPANY_TABLES = (
    "counter", "customer", "driving_time", "event_idea", "guide_article", "item_group", "member", "old_address", "page_text", "plan", "price_rule",
    "question", "request_key", "setting", "truck", "zone", "assistant_call", "activity", "import_batch", "page_text_version", "trip", "trip_crew",
    "stored_file", "item", "orders", "change_request", "contract", "email", "hold", "import_row", "inquiry", "order_line", "order_version", "payment",
    "refusal", "reservation", "return_count", "stock_change", "stock_day", "stop", "thread_message", "crew_action", "draft", "ledger_entry",
    "open_point", "photo", "refund", "damage",
)  # fmt: skip
# Needed before the company is known, or about the installation as a whole. docs/architecture.md explains each of them.
SHARED_TABLES = ("login_session", "sign_in_link", "payment_message", "simulator_page", "job", "rate_hit", "error_note", "system_note", "proof_run")
# Rows of these tables are only added. The app cannot change or delete them.
ONLY_ADD = ("ledger_entry", "activity", "contract", "crew_action")
# What a customer may read in the portal, besides the own customer row and the own orders. All of these name their order.
PORTAL_TABLES = (
    "order_version", "order_line", "ledger_entry", "payment", "refund", "contract", "stop", "photo", "damage", "return_count", "thread_message", "change_request",
)  # fmt: skip

ENDED = "NOT is_current AND ends_at <= now()"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION current_company() RETURNS uuid LANGUAGE sql STABLE AS
          $$ SELECT NULLIF(current_setting('app.workspace_id', true), '')::uuid $$;
        CREATE FUNCTION current_customer() RETURNS bigint LANGUAGE sql STABLE AS
          $$ SELECT NULLIF(current_setting('app.customer_id', true), '')::bigint $$;
        GRANT USAGE ON SCHEMA public TO foldwell_app, foldwell_portal, foldwell_cleaner;
        GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO foldwell_app;
        GRANT USAGE ON SEQUENCE entity_ids TO foldwell_portal;
    """)

    op.execute(f"""
        ALTER TABLE workspace ENABLE ROW LEVEL SECURITY;
        GRANT SELECT, INSERT, UPDATE ON workspace TO foldwell_app;
        CREATE POLICY all_companies ON workspace TO foldwell_app USING (true) WITH CHECK (true);
        GRANT SELECT, DELETE ON workspace TO foldwell_cleaner;
        CREATE POLICY ended ON workspace TO foldwell_cleaner USING ({ENDED});
    """)
    for table in SHARED_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO foldwell_app")
    op.execute("GRANT SELECT, DELETE ON payment_message, job TO foldwell_cleaner")

    for table in COMPANY_TABLES:
        rights = "SELECT, INSERT" if table in ONLY_ADD else "SELECT, INSERT, UPDATE, DELETE"
        op.execute(f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            GRANT {rights} ON {table} TO foldwell_app;
            CREATE POLICY one_company ON {table} TO foldwell_app
              USING (workspace_id = current_company()) WITH CHECK (workspace_id = current_company());
            GRANT SELECT, DELETE ON {table} TO foldwell_cleaner;
            CREATE POLICY ended ON {table} TO foldwell_cleaner USING (workspace_id IN (SELECT id FROM workspace));
        """)

    # The second wall between customers.
    op.execute("""
        GRANT SELECT ON customer, orders, stored_file TO foldwell_portal;
        CREATE POLICY own_row ON customer FOR SELECT TO foldwell_portal
          USING (workspace_id = current_company() AND id = current_customer());
        CREATE POLICY own_orders ON orders FOR SELECT TO foldwell_portal
          USING (workspace_id = current_company() AND customer_id = current_customer());
    """)
    own_order = """workspace_id = current_company() AND EXISTS (
        SELECT 1 FROM orders o WHERE o.workspace_id = {table}.workspace_id AND o.id = {table}.order_id AND o.customer_id = current_customer())"""
    for table in PORTAL_TABLES:
        op.execute(f"GRANT SELECT ON {table} TO foldwell_portal")
        op.execute(f"CREATE POLICY own_orders ON {table} FOR SELECT TO foldwell_portal USING ({own_order.format(table=table)})")
    op.execute(
        f"CREATE POLICY own_files ON stored_file FOR SELECT TO foldwell_portal USING (audience = 'customer' AND {own_order.format(table='stored_file')})"
    )
    op.execute("GRANT INSERT ON thread_message TO foldwell_portal")
    op.execute(f"""CREATE POLICY write_own ON thread_message FOR INSERT TO foldwell_portal
        WITH CHECK (author = 'customer' AND {own_order.format(table="thread_message")})""")

    # Ledger entries are never changed. Only the clean-up of ended demo copies may remove them.
    op.execute("""
        CREATE FUNCTION keep_ledger() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' AND current_user = 'foldwell_cleaner' THEN RETURN OLD; END IF;
          RAISE EXCEPTION 'Ledger entries cannot be changed. Write a correction that names the entry.' USING ERRCODE = 'restrict_violation';
        END $$;
        CREATE TRIGGER keep_ledger BEFORE UPDATE OR DELETE ON ledger_entry FOR EACH ROW EXECUTE FUNCTION keep_ledger();
        CREATE TRIGGER keep_whole_ledger BEFORE TRUNCATE ON ledger_entry FOR EACH STATEMENT EXECUTE FUNCTION keep_ledger();
    """)

    # Copies the demo company into an empty copy. It runs with the rights of the owner, because the app may never see
    # two companies at once. That is why it checks both of them itself.
    tables = ", ".join(f"'{table}'" for table in COMPANY_TABLES)
    op.execute(f"""
        CREATE FUNCTION copy_company(source uuid, goal uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DECLARE
          name text;
          columns text;
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM workspace WHERE id = source AND kind = 'demo') THEN
            RAISE EXCEPTION 'Only a demo company can be copied.';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM workspace WHERE id = goal AND kind IN ('visitor', 'proof')) THEN
            RAISE EXCEPTION 'The goal must be a visitor copy or a proof run.';
          END IF;
          FOREACH name IN ARRAY ARRAY[{tables}] LOOP
            SELECT string_agg(quote_ident(attname), ', ' ORDER BY attnum) INTO columns FROM pg_attribute
              WHERE attrelid = name::regclass AND attnum > 0 AND NOT attisdropped AND attgenerated = '' AND attname <> 'workspace_id';
            EXECUTE format('INSERT INTO %I (workspace_id, %s) SELECT $1, %s FROM %I WHERE workspace_id = $2', name, columns, columns, name)
              USING goal, source;
          END LOOP;
        END $$;
        REVOKE ALL ON FUNCTION copy_company(uuid, uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION copy_company(uuid, uuid) TO foldwell_app;
    """)

    # A shared plan can live in the copy of another visitor. Whoever knows its long code may learn in which one.
    op.execute("""
        CREATE FUNCTION company_of_plan(plan_code text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT p.workspace_id FROM plan p JOIN workspace w ON w.id = p.workspace_id
          WHERE p.code = plan_code AND (w.ends_at IS NULL OR w.ends_at > now())
          ORDER BY w.is_current DESC, w.created_at LIMIT 1
        $$;
        REVOKE ALL ON FUNCTION company_of_plan(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION company_of_plan(text) TO foldwell_app;
    """)

    # Copies of the demo share the files of the original, so a file may go only when no company at all knows it.
    # The answer names nothing but files that nobody knows.
    op.execute("""
        CREATE FUNCTION files_without_owner(keys text[]) RETURNS SETOF text
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT key FROM unnest(keys) AS key WHERE NOT EXISTS (SELECT 1 FROM stored_file WHERE storage_key = key)
        $$;
        REVOKE ALL ON FUNCTION files_without_owner(text[]) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION files_without_owner(text[]) TO foldwell_app;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION files_without_owner(text[])")
    op.execute("DROP FUNCTION company_of_plan(text)")
    op.execute("DROP FUNCTION copy_company(uuid, uuid)")
    op.execute("DROP TRIGGER keep_whole_ledger ON ledger_entry")
    op.execute("DROP TRIGGER keep_ledger ON ledger_entry")
    op.execute("DROP FUNCTION keep_ledger()")
    op.execute("DROP POLICY write_own ON thread_message")
    op.execute("DROP POLICY own_files ON stored_file")
    for table in PORTAL_TABLES:
        op.execute(f"DROP POLICY own_orders ON {table}")
    op.execute("DROP POLICY own_orders ON orders")
    op.execute("DROP POLICY own_row ON customer")
    for table in (*COMPANY_TABLES, "workspace"):
        op.execute(f"DROP POLICY ended ON {table}")
        op.execute(f"DROP POLICY {'all_companies' if table == 'workspace' else 'one_company'} ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for table in (*COMPANY_TABLES, *SHARED_TABLES, "workspace"):
        op.execute(f"REVOKE ALL ON {table} FROM foldwell_app, foldwell_portal, foldwell_cleaner")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM foldwell_app, foldwell_portal")
    op.execute("REVOKE USAGE ON SCHEMA public FROM foldwell_app, foldwell_portal, foldwell_cleaner")
    op.execute("DROP FUNCTION current_company()")
    op.execute("DROP FUNCTION current_customer()")
