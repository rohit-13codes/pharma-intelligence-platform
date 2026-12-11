# PIAP project summary

PIAP is a synthetic pharmaceutical operations and analytics portfolio application. Its two analytical views cover a monthly commercial market series and a separate operational retail ledger. The key engineering decision was to preserve the connection between a business action, its inventory and cost effects, and the actor who performed it.

| Area | Implemented scope |
| --- | --- |
| Catalog and stock | 1,000 medicines, 50 suppliers, batch expiry, stock transactions, receipt layers and FEFO allocation. |
| Commerce and finance | Invoices, returns, independently reviewed purchase orders, partial receipts, net revenue, COGS and cost-coverage reporting. |
| Analytics and forecasting | Commercial and retail dashboards, 1,000 eligible SKU projections, chronological evaluations, ABC/XYZ classification and inbound-aware replenishment. |
| Access and administration | Six roles, sessions, email verification, administrator approval, password recovery, audit and quarantine controls. |
| Operations | Local TLS, runtime grants, metrics, a durable SMTP queue, encrypted backup and verified recovery, staging configuration, and an AWS design. |

Designed and implemented independently with AI assistance. The author reviewed the code, ran repeatable local tests, and recorded outcomes and limits. No real customer, patient, partnership, or production deployment is represented.

## v2.0 roadmap

These are proposed workstreams. Progress to the next workstream after verifying the preceding data and deployment boundaries.

1. **Verified deployment.** Run Docker and hosted CI on an authorized host, configure verified SMTP, perform off-host restores, and add external monitoring, incident thresholds and capacity baselines.
2. **Multi-location inventory.** Add location-scoped stock, transfer ledgers, location-level reorder settings and concurrency tests. Design a tenant boundary separately, with isolation and recovery tests before considering SaaS access.
3. **Finance localization.** Introduce explicit currency per financial document and auditable exchange rates. Prototype configurable Indian GST workflows with qualified review and reconciliation fixtures before commercial use.
4. **Operational interfaces.** Add barcode-assisted lot selection, a supplier portal, mobile workflows and idempotent ERP integrations after stabilizing API contracts.
5. **Forecasting and explainability.** Compare richer intermittent models and calibrated uncertainty against chronological baselines. Evaluate with approved real-world demand and lead-time data. Keep an explainable assistant advisory with traceable calculations and permissions.
6. **Quality-system validation.** Engage qualified domain and regulatory reviewers before using the software in a regulated workflow. Establish validation plans, controlled changes, incident handling and documented release authority.

[Architecture](ARCHITECTURE.md) · [Release evidence](RELEASE_NOTES.md) · [Known limitations](KNOWN_LIMITATIONS.md)
