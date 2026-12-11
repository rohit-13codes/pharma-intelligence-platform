"""Default grants and endpoint policy. Endpoints absent from the map are denied."""

READ = {"dashboard.read", "catalog.read", "inventory.read"}
SALES = {"sales.read", "sales.write"}
PURCHASE = {"purchase.read", "purchase.create"}
ANALYTICS = {"finance.read", "forecast.read", "reports.export"}
DEFAULT_ROLES = {
    "administrator": set(),
    "manager": READ | SALES | PURCHASE | ANALYTICS | {
        "catalog.write", "sales.return", "purchase.approve", "imports.manage", "quarantine.manage",
    },
    "pharmacist": READ | SALES | {"quarantine.read"},
    "inventory_manager": READ | PURCHASE | {
        "catalog.write", "batch.write", "inventory.write", "purchase.receive", "quarantine.read",
    },
    "data_analyst": READ | ANALYTICS,
    "viewer": READ,
}
DEFAULT_ROLES["manager"].add("quarantine.read")
DEFAULT_ROLES["administrator"] = set().union(*DEFAULT_ROLES.values(), {"users.manage", "roles.manage", "audit.read"})

POLICY = {
    **dict.fromkeys(("get_dashboard",), "dashboard.read"),
    **dict.fromkeys(("medicines", "medicine", "suppliers", "supplier"), "catalog.read"),
    **dict.fromkeys(("create_medicine", "edit_medicine", "deactivate_medicine", "create_supplier",
                     "edit_supplier", "link_supplier", "set_lead_time"), "catalog.write"),
    **dict.fromkeys(("batches", "expiry", "inventory", "movements"), "inventory.read"),
    "create_batch": "batch.write", "receive": "purchase.receive", "issue": "inventory.read",
    **dict.fromkeys(("create_invoice", "quote_invoice"), "sales.write"),
    **dict.fromkeys(("invoices", "fetch_invoice", "sales_history"), "sales.read"),
    **dict.fromkeys(("reverse_invoice", "return_items"), "sales.return"),
    "create_purchase": "purchase.create", "receive_purchase": "purchase.receive",
    **dict.fromkeys(("purchases", "fetch_purchase", "change_status"), "purchase.read"),
    **dict.fromkeys(("financials", "supplier_summary", "analytics", "quality"), "finance.read"),
    **dict.fromkeys(("categories", "forecasts", "insights", "rolling_demand"), "forecast.read"),
    **dict.fromkeys(("import_columns", "template", "history", "import_data"), "imports.manage"),
    "download": "reports.export",
    "profile": "authenticated", "change_password": "authenticated", "logout": "authenticated",
    **dict.fromkeys(("list_users", "create_user", "edit_user", "list_registrations", "review_registration"), "users.manage"),
    "list_roles": "roles.manage", "edit_role": "roles.manage", "audit_log": "audit.read", "operational_status": "audit.read",
    "quarantine_list": "quarantine.read", "inspect_return": "quarantine.manage",
}
