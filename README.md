# Pharma Intelligence & Analytics Platform

**From batch-level stock to demand forecasts and financial reporting in one auditable application.**

PIAP is an independent, AI-assisted portfolio project for pharmaceutical operations analytics. It links catalog and inventory activity to sales, purchasing, financial reporting, and demand planning. The records are fictional. The application is intended for demonstration and technical evaluation.

## Business problem and solution

Stock, purchasing, and sales often sit in separate systems. That makes it harder to link a sale to its batch and receipt cost, understand why an item is at risk of running out, or trace who approved a purchase. PIAP combines these workflows in one PostgreSQL-backed ledger. Transactional stock updates, evidence-based costing, permission checks, and explainable stock signals make the resulting decisions easier to inspect.

| Demo dataset | Size |
| --- | ---: |
| Medicine catalog | 1,000 SKUs |
| Supplier directory | 50 suppliers |
| Synthetic historical retail seed | 100,000 sale lines |
| Independent monthly commercial series | 768 records across four fictional markets |
| Saved SKU demand projections | 1,000 |
| Default roles | 6 |

The active demo also contains one separately recorded retail line. Commercial sales and retail operations answer different questions and are reported separately.

## Application preview

[![Commercial overview with portfolio sales cards and charts](documentation/screenshots/overview.png)](documentation/screenshots/overview.png)

| Demand forecasting | Inventory intelligence |
| --- | --- |
| [![Demand forecast and model evaluation](documentation/screenshots/demand-forecasting.png)](documentation/screenshots/demand-forecasting.png) | [![Inventory diagnostics and stock-policy table](documentation/screenshots/inventory-intelligence.png)](documentation/screenshots/inventory-intelligence.png) |

[Full screenshot gallery](documentation/SCREENSHOTS.md) · [Three-minute and five-minute demo scripts](DEMO_SCRIPT.md)

## Features

- **Commerce and inventory.** Medicine and supplier management, batch expiry, first-expiry-first-out sales, receipt-layer costs, independent purchase approval, split receipts and return quarantine.
- **Analytics and planning.** Separate commercial and retail dashboards, historical financial reconciliation, saved demand forecasts, inventory classification and explainable replenishment recommendations.
- **Data exchange.** CSV and XLSX import preview and transactional commit, plus CSV, XLSX and PDF report downloads.
- **Identity and operations.** Registration, email verification, administrator approval, password reset, role-based authorization, append-only audit events, health probes and backup recovery.

## Architecture

```mermaid
flowchart LR
    Browser["React, TypeScript, Tailwind, Recharts"] --> Edge["Vite locally / Caddy in staging"]
    Edge --> API["FastAPI"]
    API --> PG[("PostgreSQL 17")]
    Alembic["Alembic migration owner"] --> PG
    Train["Offline Pandas / NumPy / scikit-learn training"] --> PG
    Train --> Files["Versioned forecast ZIP and demand JSON"]
    Files --> API
    Mail["Optional SMTP worker"] --> PG
    PG --> Recovery["Archive, encrypted backup and verified restore"]
```

SQLAlchemy separates service queries from persistence models and API schemas. Catalog, suppliers, batches, stock movements and receipt layers form the operational ledger. Invoices and returns link effects to their source movements. Purchase orders retain decision and receipt history. Identities, roles, sessions and audit events are stored separately. See [database entities, financial units and metric definitions](ARCHITECTURE.md).

## Forecasting and inventory methodology

The aggregate trainer compares a last-observation baseline, moving average, linear regression, random forest and gradient boosting. Inputs include lagged demand, trailing means and calendar terms. Chronological train, validation and held-out windows keep future observations out of the forecasting inputs. Candidates are selected by validation MAE. The separate rolling-origin pipeline evaluates portfolio, category and eligible SKU series. It adds SBA for eligible intermittent SKU demand.

Selected portfolio candidates from the saved synthetic-data evaluation:

| Horizon | Validation-selected model | Validation MAE | Held-out MAE | Held-out RMSE | Held-out WAPE |
| ---: | --- | ---: | ---: | ---: | ---: |
| 7 days | Moving Average | 23.30 | 47.62 | 58.45 | 7.94% |
| 30 days | Gradient Boosting | 46.94 | 46.32 | 55.13 | 7.44% |
| 90 days | Gradient Boosting | 47.15 | 49.85 | 60.64 | 7.98% |

MAE and RMSE are daily units. The separate 30-day rolling portfolio evaluation selected trailing mean with held-out MAE **44.23 daily units** and WAPE **6.99%**. The findings describe synthetic holdouts. See the [complete evaluation tables](DEVELOPMENT_PROGRESS.md#measured-forecasts).

ABC ranks annual retail revenue. XYZ classifies daily demand variability. Safety stock uses demand variation and lead time. Reorder points combine lead-time demand and safety stock. Purchase suggestions further account for eligible inbound orders and the review cycle. Shortage and reorder suggestions are advisory rather than automatic purchase decisions.

## Security and access

The API checks permissions against database-backed sessions. Passwords use Argon2id. The browser uses HttpOnly session cookies and credentialed origin checks. Refresh tokens rotate, and password resets revoke existing sessions. A verified applicant awaits administrator approval before receiving Viewer access. Purchase orders require a reviewer different from the creator. Restricted PostgreSQL logins can append audit events without rewriting or truncating the audit log.

The default roles are **Administrator, Manager, Pharmacist, Inventory Manager, Data Analyst, and Viewer**. See the [permission matrix](PERMISSION_MATRIX.md), [security guide](SECURITY.md), and [threat model](THREAT_MODEL.md).

## Install and run locally

Use Python 3.13, PostgreSQL 17 and Node.js 24 or newer. Run from the repository root. Configure an existing PostgreSQL service and use a new database for the following fresh-demo steps.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
$env:PYTHONPATH = 'backend'
```

In the ignored `.env`, set the owner `DATABASE_URL` with an appropriately encoded password. Provision a fresh database with that role as owner. Generate the signing key privately, then migrate, seed, and create the first administrator.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
if (!(Test-Path .local/auth-signing-key)) {
  .\.venv\Scripts\python.exe -c "from secrets import token_urlsafe; print(token_urlsafe(48))" |
    Set-Content -Encoding ascii .local/auth-signing-key
}
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m piap.seed
.\.venv\Scripts\python.exe -m piap.seed_business --as-of 2026-12-09
.\.venv\Scripts\python.exe -m piap.init_admin admin
.\.venv\Scripts\python.exe -m piap.train_forecasts
.\.venv\Scripts\python.exe -m piap.rolling_demand
```

For a restricted local runtime, have a database operator with role-provisioning rights run `python scripts/provision_runtime.py piap_app_demo .local/runtime-url` using its authorized connection, then supply the resulting database URL to the API. Keep owner credentials separate for migration and backup. Use the [Windows compatibility and deployment instructions](OPERATIONS_RUNBOOK.md) if native SQLAlchemy extensions are blocked.

Start the API in one PowerShell terminal:

```powershell
$env:PYTHONPATH = 'backend'
$env:DATABASE_URL = (Get-Content .local/runtime-url -Raw).Trim()
$env:AUTH_SIGNING_KEY = (Get-Content .local/auth-signing-key -Raw).Trim()
$env:FORECAST_ARTIFACT = (Resolve-Path .local/day3-forecasts.zip).Path
$env:DEMAND_ARTIFACT = (Resolve-Path .local/day4-demand.json).Path
$env:AUTH_LOCAL_EMAIL = 'true'
.\.venv\Scripts\python.exe -m uvicorn piap.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Start the frontend in another:

```powershell
npm.cmd --prefix frontend run dev
```

Open [PIAP](http://127.0.0.1:5173) and sign in with the administrator you created. Open [Swagger](http://127.0.0.1:8000/docs) or the [OpenAPI document](http://127.0.0.1:8000/openapi.json) while the API is running. Routes enforce authorization separately from the API documentation.

| Configuration | Use |
| --- | --- |
| `DATABASE_URL`, `AUTH_SIGNING_KEY` | Runtime database connection and private session-signing key. |
| `AUTH_ORIGINS`, `TRUSTED_HOSTS`, `AUTH_SECURE_COOKIES` | Explicit browser origins and hosts. Enable secure cookies under HTTPS. |
| `FORECAST_ARTIFACT`, `DEMAND_ARTIFACT` | Paths to the generated forecasting artifacts. |
| `AUTH_LOCAL_EMAIL`, `AUTH_EMAIL_APP_URL` | Loopback outbox mode and canonical frontend origin. Read links from private `.local/auth-mail/`. |
| `AUTH_EMAIL_MODE`, `SMTP_*`, `MAIL_TOKEN_KEY` | Optional SMTP queue on migration `0009`. Use the separate TLS-configured worker and private provider secrets. |

The existing demo runs on its approved database revision. Take and verify a backup before any in-place upgrade.

## Docker, testing, and recovery

On an authorized Docker-capable host, generate staging secrets with `python scripts/staging.py secrets`, populate `.local/staging.env` from `deployment/staging.env.example`, and run `python scripts/staging.py check` followed by `python scripts/staging.py start`. PostgreSQL stays on the private network. See the [Docker and native operations runbook](OPERATIONS_RUNBOOK.md) for certificates, forecast files, and shutdown instructions.

Use dedicated PostgreSQL databases for tests. Run `python -m pytest backend/tests`, `python scripts/verify_runtime.py` with the runtime role, and `npm --prefix frontend run build`. Use separate database, API and frontend instances for browser tests. The current candidate passed PostgreSQL regression, strict TypeScript, the production build and sandboxed Edge verification. [Release test evidence](RELEASE_NOTES.md)

The 25-client local test completed 7,205 requests in 300.81 seconds with zero errors, 23.95 requests/s and 1.12 s P95. The last 40-table encrypted recovery drill restored in 5.48 seconds. These are local measurements. [Load report](LOAD_TEST_REPORT.md) · [Disaster recovery](DISASTER_RECOVERY.md)

## Release status and roadmap

The **v1.0.0 candidate** is prepared for review. Docker runtime, hosted CI, real SMTP delivery, AWS deployment and off-host recovery remain verification gates. Forecasts and financial measures describe fictional data and a single operation with USD reporting. The [known limitations](KNOWN_LIMITATIONS.md) and [v2.0 roadmap](PROJECT_SUMMARY.md#v20-roadmap) describe what remains.

**Author and licensing.** This is an independent, AI-assisted project maintained by its owner. MIT is recommended for public portfolio reuse, subject to the owner's approval. A project license has yet to be applied. Publication instructions are in [CONTRIBUTING.md](CONTRIBUTING.md).


Third-party attribution and dependency licensing are documented in [Third-party notices](THIRD_PARTY_NOTICES.md).
