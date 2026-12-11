-- Applied by scripts/provision_runtime.py as the database owner after Alembic.
-- The provisioner substitutes a deployment-specific name for piap_runtime.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'piap_runtime') THEN
        CREATE ROLE piap_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname = 'piap_runtime' AND
                  (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) THEN
        RAISE EXCEPTION 'piap_runtime must be an unprivileged NOLOGIN group';
    END IF;
END
$$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC, piap_runtime;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM piap_runtime;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM piap_runtime;
GRANT USAGE ON SCHEMA public TO piap_runtime;

GRANT SELECT ON products, markets, monthly_sales, medicines, suppliers, supplier_medicines,
    batches, stock_movements, sale_records, invoices, invoice_allocations, invoice_reversals,
    purchase_orders, purchase_order_lines, purchase_order_events, goods_receipts, goods_receipt_movements,
    historical_sale_costs, import_runs, imported_receipts, invoice_returns, invoice_return_lines,
    supplier_lead_times, purchase_order_creators, purchase_decisions, return_quarantine,
    inventory_cost_layers, inventory_layer_allocations, auth_users, auth_account_tokens, auth_roles,
    auth_role_permissions, auth_user_roles, auth_sessions, auth_refresh_tokens, auth_login_limits,
    audit_events TO piap_runtime;

GRANT INSERT ON medicines, suppliers, supplier_medicines, batches, stock_movements, sale_records,
    invoices, invoice_allocations, invoice_reversals, purchase_orders, purchase_order_lines,
    purchase_order_events, goods_receipts, goods_receipt_movements, historical_sale_costs, import_runs,
    imported_receipts, invoice_returns, invoice_return_lines, supplier_lead_times,
    purchase_order_creators, purchase_decisions, return_quarantine, inventory_cost_layers,
    inventory_layer_allocations, auth_users, auth_account_tokens, auth_role_permissions,
    auth_user_roles, auth_sessions, auth_refresh_tokens, auth_login_limits TO piap_runtime;

GRANT UPDATE ON medicines, suppliers, supplier_medicines, batches,
    purchase_orders, purchase_order_lines, supplier_lead_times, return_quarantine,
    inventory_cost_layers, auth_users, auth_sessions, auth_refresh_tokens, auth_login_limits TO piap_runtime;
-- PostgreSQL row locks on these otherwise immutable rows require UPDATE on one column.
GRANT UPDATE (return_movement_id) ON invoice_allocations TO piap_runtime;
GRANT UPDATE (number) ON invoices TO piap_runtime;
GRANT UPDATE (code) ON auth_roles TO piap_runtime;

DO $$
BEGIN
    IF to_regclass('public.auth_mail_queue') IS NOT NULL THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON auth_mail_queue TO piap_runtime;
    END IF;
END
$$;
GRANT DELETE ON auth_account_tokens, auth_role_permissions, auth_user_roles TO piap_runtime;
REVOKE ALL ON audit_events FROM PUBLIC;
GRANT INSERT (actor_id, correlation_id, action, resource, resource_id, outcome, before, after)
    ON audit_events TO piap_runtime;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO piap_runtime;
ALTER TABLE audit_events ENABLE ALWAYS TRIGGER audit_append_only;
COMMIT;
