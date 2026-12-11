# Development progress

## Day 1 · 2026-12-09

| Stage | Result |
| --- | --- |
| Workspace inventory | Initial repository contained `.gitignore`, `backend/requirements.txt`, and empty project directories. Inspected installed Python packages and checked Node, npm, Git, and PostgreSQL. |
| Runtime validation | Python 3.13.17 passed `pip check`. FastAPI, psycopg, pandas, and NumPy imported. Windows application control blocked the installed SQLAlchemy native extension and SciPy's `_ufuncs` during the scikit-learn import. The official pure-Python SQLAlchemy build ran the backend. The dashboard has no scikit-learn dependency at runtime. |
| Database | PostgreSQL 17.12 authenticated on the dedicated loopback cluster at port 55432. Alembic upgraded to revision `0001`, and `alembic check` found no schema drift. |
| Demo data | Seeded 768 unique product-market-month sales rows. Verified reseeding preserves the row count. |
| API | Three PostgreSQL integration tests passed, covering health, aggregate reconciliation, repeatable seed, filters, and validation. Live HTTP checks confirmed health and a six-month East-market request. |
| Dashboard | Implemented a responsive layout with React, TypeScript, Tailwind, shadcn/ui cards, and Recharts. A clean `npm ci` and the production build passed. |
| Browser verification | Edge passed live API integration, chart and product-table rendering, market and period filters, sidebar navigation, the 390 px layout, and recovery from an injected HTTP 503. The mobile product table displays net revenue without horizontal scrolling. |
| Documentation | Added setup instructions, architecture and metric definitions, and permanent repository development guidance. |

The existing PostgreSQL service on port 5432 accepted connections and required credentials. The demo uses its own database cluster and generated local credentials. Application-control settings stayed enabled. Vite 7 uses the official portable builds of Rollup and esbuild through npm overrides. The production build reported a 729 kB minified JavaScript bundle, and the backend test run emitted a Starlette warning about the installed HTTPX test-client transport.

## Day 2 · Pharmaceutical business modules

| Stage | Verified result |
| --- | --- |
| Schema | Additive Alembic revision `0002` upgraded the demo and a fresh verification database. `alembic check` found no schema drift. The original 768 dashboard rows remain. |
| Dataset | Seeded 1,000 medicines, 50 suppliers, 2,000 batches, 1,846 opening receipt movements, and 100,000 historical sales lines. Repeating the same seed kept all counts unchanged. |
| Backend | All six PostgreSQL integration tests passed. Tests cover Day 1 aggregates, medicine validation and deactivation, supplier relationships and KPIs, expiry and FEFO, valuation, and competing sales. One competing sale succeeded and the other returned HTTP 409 with the expected stock balance. |
| Frontend | The TypeScript and production build passed. Edge verified the dashboard and all five business pages, including creating and editing a medicine, linking a supplier, registering and receiving a batch, rejecting insufficient-stock sales, recording a valid sale, purchase history, expiry filters, and 390 px layouts. |
| Runtime | The local dashboard and API are available on ports 5173 and 8000. Verification used a separate database so browser writes did not change demo data. |

### Dependency compatibility

- The Windows application-control log contains a historical SciPy block. The installed SciPy 1.18.1 wheel declares a Windows x64 CPython 3.13 tag. Its `_ufuncs` extension and scikit-learn 1.9.1 imported in the Day 2 run, and a regression fit returned the expected prediction. The previous failure did not reproduce. Windows policy stayed in place. [Microsoft App Control event documentation](https://learn.microsoft.com/windows/security/application-security/application-control/app-control-for-business/operations/event-id-explanations)
- SQLAlchemy's native extension still fails to load under application control. The upstream pure-Python SQLAlchemy 2.1.10 build still runs the API and migrations. [SQLAlchemy installation documentation](https://docs.sqlalchemy.org/en/21/intro.html)
- PyPI lists the matching SciPy Windows wheel and SQLAlchemy source archive, both served by `files.pythonhosted.org`. [SciPy release metadata](https://pypi.org/pypi/scipy/1.18.1/json) · [SQLAlchemy release metadata](https://pypi.org/pypi/SQLAlchemy/2.1.10/json)
- All 166 resolved frontend lockfile entries use the official npm registry and carry integrity hashes. The installed overrides resolve to the upstream `@rollup/wasm-node` 4.70.1 and `esbuild-wasm` 0.28.2. A clean `npm ci` passed without force, and the npm audit reported zero known vulnerabilities during verification.
- The build still reports a large minified entry bundle of about 748 kB. The FastAPI test client emitted the existing Starlette HTTPX deprecation warning.

### MVP limits

Inventory supports one stock location. The receipt date drives supplier performance, and expected dates are optional. Purchase orders, backorders, and stock transfer workflows are outside this MVP. The API has no login or role separation and should remain bound to loopback. Historical imports and live sales remain separate from the Day 1 dashboard aggregates.

## Day 3 · Analytics, forecasting and inventory intelligence

### Dataset and results

- Demo PostgreSQL contained 100,000 retail sales lines, 1,000 medicines, 2,000 batches and 50 suppliers. The 768 commercial records remained separate. The retail history spans 730 completed UTC days from 2024-12-09 to 2026-12-08.
- Retail data had zero duplicate reference keys, 859 additional lines with matching date, SKU, quantity and price, and zero missing values in the required sales and catalog fields examined. The 100,000 imports had no attributable batch cost. Repeated attributes were retained. The 1.5 × IQR rule flagged eight daily demand totals and zero per-line quantities or prices.
- Retail volume averaged 615.74 units/day with sample standard deviation 58.95, median 613 and range 467–835. Friday averaged 625.68 units and Sunday 606.99. November averaged 635.08 and July 604.39. These are descriptive differences from pseudorandom retail data.
- December 2025 through November 2026 generated $5,665,333.46 in retail sales on 224,947 units across 50,024 lines. Gross margin was unavailable because the sales in this window lack attributable inventory cost. PostgreSQL integration tests separately verified covered margin on a receipt-linked sale and exclusion of mixed-cost batches.
- On 2026-12-09, the demo had 114 shortage flags, 815 excess flags, 185 near-expiry SKUs and 184 SKUs with expired stock. Expired on-hand inventory had an estimated replacement value of $342,721.02. No attributable expired-disposal cost was available in the demo. The insights rules generated 168 replenishment suggestions. No dead-stock or demand-increase signals met the demo rules on that date. A test fixture verified the demand-increase trigger and freshness cutoff.

### Measured forecasts

Train 2024-12-09 through 2026-06-11, validation 2026-06-12 through 2026-09-09, held-out test 2026-09-10 through 2026-12-08. Results below use the portfolio series. MAE and RMSE are in daily units. WAPE and signed bias are percentages. [Formulas and model lifecycle](ARCHITECTURE.md#forecasting-lifecycle)

| Days | Model | Val MAE | Val RMSE | Val WAPE | Val bias | Test MAE | Test RMSE | Test WAPE | Test bias |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 7 | Naive | 52.86 | 60.79 | 9.05% | 9.05% | 72.43 | 77.55 | 12.08% | 8.74% |
| 7 | **Moving Average** | **23.30** | 31.59 | 3.99% | 1.39% | 47.62 | 58.45 | 7.94% | 2.36% |
| 7 | Linear Regression | 29.12 | 40.46 | 4.99% | 4.34% | 45.91 | 56.84 | 7.66% | 1.88% |
| 7 | Random Forest | 31.79 | 43.23 | 5.44% | 5.44% | 46.72 | 58.25 | 7.79% | 1.32% |
| 7 | Gradient Boosting | 30.33 | 40.66 | 5.19% | 5.07% | 48.00 | 58.69 | 8.01% | 1.37% |
| 30 | Naive | 60.60 | 72.06 | 9.95% | 4.63% | 48.60 | 60.29 | 7.80% | 4.68% |
| 30 | Moving Average | 47.29 | 68.56 | 7.77% | -2.80% | 44.15 | 53.10 | 7.09% | -1.26% |
| 30 | Linear Regression | 47.76 | 65.84 | 7.85% | -0.10% | 44.47 | 53.41 | 7.14% | -1.66% |
| 30 | Random Forest | 49.81 | 67.23 | 8.18% | 0.19% | 47.81 | 56.16 | 7.68% | -2.72% |
| 30 | **Gradient Boosting** | **46.94** | 65.98 | 7.71% | -0.48% | 46.32 | 55.13 | 7.44% | -2.39% |
| 90 | Naive | 54.79 | 65.94 | 8.99% | 4.50% | 52.07 | 65.04 | 8.34% | 4.43% |
| 90 | Moving Average | 47.74 | 62.60 | 7.83% | -2.93% | 48.42 | 59.50 | 7.76% | -1.47% |
| 90 | Linear Regression | 47.24 | 59.84 | 7.75% | -0.33% | 48.39 | 59.58 | 7.75% | -1.33% |
| 90 | Random Forest | 48.45 | 60.93 | 7.95% | -0.52% | 49.90 | 60.73 | 7.99% | -2.30% |
| 90 | **Gradient Boosting** | **47.15** | 60.09 | 7.74% | -0.44% | 49.85 | 60.64 | 7.98% | -2.41% |

The portfolio forecast totals starting 2026-12-09 were 4,442.59 units for 7 days, 18,587.24 for 30 days and 55,857.25 for 90 days. Three horizons were saved for each of nine scopes, the portfolio plus eight categories. Lowest held-out MAE belonged to Linear Regression at 7 and 90 days and Moving Average at 30 days. The forecast artifact retains the validation selections. Aggregate demand on randomized synthetic data can be comparatively stable, and one chronological validation and test origin gives limited evidence about model rankings.

### Verification and limits

| Check | Result |
| --- | --- |
| PostgreSQL and schema | Dedicated PostgreSQL verification database at Alembic `0002`. `alembic check` found no drift. Day 3 uses the existing schema. Demo counts were verified with no reset or reseed. |
| Backend | 14 tests passed in 40.13 seconds, including prior regressions, SQL reconciliation, cost attribution and expiry, filtering, forecasting accuracy on a known periodic series, split leakage checks, and artifact read/write and error states. The existing Starlette HTTPX deprecation warning remains. |
| Training resources | A measured nine-scope training run took 22.00 seconds with a 219.7 MiB peak working set for the Python process. The resulting ZIP is about 1.05 MiB. Memory for PostgreSQL and the browser was outside this measurement. |
| Dependencies and frontend | `pip check` passed. TypeScript and Vite production build passed. The minified main bundle is about 783 kB and still triggers Vite's chunk-size warning. |
| Browser | Sandboxed Edge verified the built frontend at 1440 and 390 px on the dedicated database. The Day 3 suite checked filter interactions, charts, keyboard expansion, pagination, an empty result, injected HTTP 503 recovery and no viewport overflow. The Day 1–2 browser suite also passed. Edge's GPU process initially failed within the command sandbox. Running the verification command outside it allowed Edge to start with its own sandbox enabled. |
| Scope | Forecasts cover the portfolio and categories. SKU inventory recommendations use observed sales and fixed stock-policy assumptions. Confidence intervals, intermittent-demand SKU models, measured lead-time distributions and inbound orders remain future work. This milestone validates a local synthetic demo. |

## Day 4 · Commerce, financial analytics and reporting · 2026-12-10

| Area | Result |
| --- | --- |
| Database | Upgraded the existing demo and dedicated verification database from the Day 3 schema to Alembic head `0005`. Both passed `alembic check`. Reviewed generated downgrade SQL and executed no downgrades. |
| Preservation | The demo retained 768 commercial records, 100,000 historical retail sale references, 1,000 medicines, 50 suppliers and 2,000 batches. Day 4 test transactions used the verification database. The demo Day 3 ZIP SHA-256 remained `E78F3567B102BA4CAF2E9F5AFAD1855CFCCE00554D752B197753A45965E885DE`. |
| Backend | 25 passed in 67.86 seconds, including all 14 Day 1–3 tests. New coverage includes FEFO, multi-SKU and mixed-cost sales, invoice rounding, both return modes, simultaneous receipt retries, transaction rollback, lead time and inbound stock, import replays, report downloads and rolling-origin leakage checks. |
| Imports | Verified CSV catalog, supplier, batch, historical sales and costed purchase receipt imports. Verified XLSX sales import, formula rejection, the 2 MiB file limit, header mapping, stable identifiers, preview rollback, whole-file rollback on a late failure, replay and conflicting duplicate handling. |
| Exports | All ten CSV report routes passed. Inspected XLSX sales report metadata and a generated XLSX template. PDFium checked page numbering on the 2-page Monthly Sales, 58-page Financial and 107-page Recommendations demo PDFs. Visually inspected the first, middle and last applicable pages. |
| Build | TypeScript and Vite 7 production build passed in 16.60 seconds during the final run. The main minified JavaScript chunk decreased from 783.14 kB to 269.12 kB. Recharts loads in a separate 433.11 kB chunk. The build emitted no chunk size warning. |
| Browser | Sandboxed Microsoft Edge passed the production-build Day 1–4 suites. Day 4 exercised purchase approval and partial receipt, invoice preview and reversal, product profitability, costed import, the rolling evaluation selector and CSV, XLSX and PDF downloads at 1440 px. All five new pages fit at 390 px after their data loaded. The original dashboard chart, mobile and HTTP 503 recovery checks passed. |
| Dependencies | `pip check` passed. ReportLab and Pillow imported with Windows security in place. The SQLAlchemy 2.1.10 source build remains the verified Windows workaround. The existing WebAssembly overrides resolve to Rollup 4.70.1 and esbuild 0.28.2. The test-only Starlette warning remains and identifies HTTPX2 as its successor. [SQLAlchemy build configuration](https://github.com/sqlalchemy/sqlalchemy/blob/main/setup.py) · [Rollup architecture](https://github.com/rollup/rollup/blob/master/ARCHITECTURE.md) · [esbuild WebAssembly package](https://www.npmjs.com/package/esbuild-wasm) · [Starlette TestClient](https://starlette.dev/testclient/) |
| Runtime | Demo API and Swagger at port 8000 and production frontend preview at port 5173, bound to loopback. |

### Sales records and financial evidence

- The 859 extra rows belong to 854 groups with identical sale date, SKU, quantity and price. The largest group has three lines. All 100,000 historical lines have distinct `DEMO-SALE-` references and zero stock movement links. The deterministic seed draws attributes independently for each reference. All lines were preserved.
- A PostgreSQL fixture reconciled a $27.00 subtotal, $2.70 discount, $24.30 net revenue, $1.22 tax and $25.52 invoice total. Two recorded receipt costs yielded $10.00 COGS, $14.30 gross profit and 58.85% gross margin. A full reversal produced a $24.30 net-revenue credit and restored the original batch balances. A separate partial-return test checked exact cumulative rounding and over-return rejection.
- The all-time synthetic retail dataset measured $11,335,860.78 net revenue over 449,487 units. Complete COGS, profit and gross margin were unavailable because the 100,000 historical events lacked actual cost evidence. Opening receipt expenditure and physical inventory valuation each measured $3,492,344.83 in the demo, which had zero Day 4 invoices, purchase orders or committed imports after testing.
- Warm loopback medians over three measured requests after one warm-up were 37.2 ms for the commercial dashboard, 830.0 ms for unfiltered financials, 14.8 ms for the rolling portfolio forecast and 328.5 / 327.2 / 405.2 ms for the monthly CSV / XLSX / PDF exports. These are local demo timings without concurrent load targets.

### Measured rolling-origin forecasts

The demo artifact held 1,000 eligible SKUs, with SBA selected for 163. The run took 4.66 seconds and used 157.7 MiB peak Python working set. The JSON is 3,517,985 bytes. Three selection windows were 2026-08-11 through 2026-09-09, 2026-09-10 through 2026-10-09, and 2026-10-10 through 2026-11-08. The held-out period ran from 2026-11-09 through 2026-12-08.

| Portfolio model | Selection MAE | Selection RMSE | Selection WAPE | Selection bias | Test MAE | Test RMSE | Test WAPE | Test bias |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive | 69.79 | 86.13 | 11.29% | 9.59% | 43.80 | 56.05 | 6.93% | 0.87% |
| Trailing mean (selected) | 49.06 | 58.95 | 7.93% | −0.86% | 44.23 | 58.33 | 6.99% | −2.70% |
| Seasonal naive | 69.68 | 86.29 | 11.27% | −0.57% | 62.83 | 76.65 | 9.93% | −0.26% |

MAE and RMSE are daily units. Model selection uses pooled MAE over the three chronological selection windows. The final test scores describe the synthetic fixture. The Day 3 forecasts remain separate.

### Day 4 file inventory

- Added backend commerce and data services in `backend/piap/commerce.py`, `commerce_models.py`, `commerce_schemas.py`, `finance.py`, `imports.py`, `tabular.py`, `reports.py`, `report_pdf.py` and `rolling_demand.py`. Integrated them in `main.py`, `db.py`, `intelligence_api.py`, `intelligence_schemas.py`, `inventory_intelligence.py`, `operations.py` and `operations_models.py`.
- Added migrations `0003_commerce.py`, `0004_partial_returns_and_reporting_indexes.py` and `0005_supplier_lead_times.py`. Updated `migrations/env.py` and `backend/requirements.txt`.
- Added `frontend/src/Performance.tsx`, `frontend/src/business/Commerce.tsx`, `CommerceUI.tsx`, `Financial.tsx` and `Transfers.tsx`. Updated routing in `App.tsx`, shared business UI, the existing Forecasts, Insights and Inventory screens and intelligence types, and `frontend/package.json`.
- Added `backend/tests/test_day4.py` and `frontend/tests/day4.browser.cjs`. Updated `README.md`, `ARCHITECTURE.md`, `CHANGELOG.md` and this progress log.

### Limits and Day 5

- This is a single-location, USD-only demonstration. Authentication, role-based approvals, tamper-resistant actor audit, configurable production tax rules, return quarantine and release, and regulated goods handling remain future work.
- Cost attribution requires a single observed receipt price or a source-supported historical unit cost. Mixed-cost lots need receipt-layer accounting. Historical receipt imports increase the current recorded balance, so reconcile source records against existing stock before committing.
- PDFs support up to 2,000 details and use standard Latin fonts. Use CSV or XLSX for large extracts and unrestricted Unicode text. Import history contains committed runs. Error details are returned during preview or commit.
- Prioritize local authentication and role separation, warehouse return quarantine, receipt-layer costing with opening balance reconciliation, and backup and recovery verification. Cross-browser, load, accessibility and multi-location verification remain future work.

## Day 5 · Authentication and business integrity · 2026-12-10

| Check | Verified result |
| --- | --- |
| PostgreSQL migrations | Both the demo and dedicated verification database upgraded to `0007`. Metadata checks found no schema drift. Generated and reviewed the downgrade SQL. No downgrade was executed. |
| Data preservation | The demo kept 768 commercial rows, all 100,000 seeded retail lines, an existing extra retail line, 1,000 medicines, 50 suppliers and 2,000 batch rows. The Day 3 forecast ZIP retained SHA-256 `E78F3567B102BA4CAF2E9F5AFAD1855CFCCE00554D752B197753A45965E885DE`. The Day 4 demand report remained in place. |
| PostgreSQL and unit tests | 32 passed in 75.23 seconds, including 25 Day 1–4 cases and seven new Day 5 scenarios. Security assertions cover Argon2id, valid and invalid sign-in, disabled accounts, expired access tokens, logout and password revocation, refresh rotation and reuse denial, login throttling, denied API and import calls, privilege restrictions, approval separation, audit actor correlation, redaction and append-only storage. |
| Business integrity | An invoice across two receipt prices recorded $8.00 COGS. A sealed return entered quarantine and prevented a two-unit sale until inspection released it. A later sale recorded $6.00 COGS across receipt and release layers. A damaged return was blocked from release and disposed at $2.00 original cost. After both returns, net revenue was $15.00, net COGS $10.00 and gross profit $5.00. Legacy concurrent inventory and receipt tests still pass. |
| Demo reconciliation | The 1,846 opening layers contain 188,427 available units, matching the batch ledger. Receipt expenditure was $3,492,344.83 and remaining inventory valuation was $3,492,322.25. The $22.58 difference matched existing costed activity. Aggregate retail COGS, gross profit and margin remain unavailable because 100,000 historical sales lack cost evidence. |
| Browser | Sandboxed Edge passed the Day 5 sign-in, profile, administration, audit, quarantine and sign-out checks at 1440 and 390 px. Viewer direct navigation and API authorization were denied. Authenticated Day 1–4 dashboard, operations, intelligence and commerce suites passed on the production build. The Day 4 fixture helper now supplies the required Origin, and approval uses a separate reviewer. |
| Production build | Strict TypeScript and Vite passed in 19.42 seconds with no chunk-size warning. The entry chunk was 274.51 kB minified, and the largest lazy chart chunk was 433.11 kB. |
| Dependencies | `pip check` passed. `npm audit` returned zero known findings. PyPA `pip-audit` checked 57 Python dependency pins and returned zero known findings. Starlette’s existing TestClient warning recommends HTTPX2. HTTPX remains pinned for the passing test transport. [Starlette TestClient](https://starlette.dev/testclient/) |
| Running demo | The application serves on loopback ports 5173 and 8000. The frontend sent its CSP header, API health returned HTTP 200, and anonymous dashboard access returned HTTP 401. First administrator setup awaits interactive password entry. |

### Day 5 file inventory

- Added backend `auth_api.py`, `security.py`, `security_models.py`, `security_schemas.py`, `permissions.py`, `init_admin.py`, `integrity_models.py`, `quarantine.py` and `cost_layers.py` under `backend/piap`.
- Updated API composition, settings and commerce schemas plus the commerce, operations, stock intelligence, retail analytics, finance, reports and import services. Added Alembic `0006_identities_sessions_and_audit.py` and `0007_approvals_quarantine_and_inventory_.py` and updated migration metadata discovery.
- Added `frontend/src/AuthShell.tsx`, `lib/session.ts` and `business/SecurityPages.tsx`. Updated routes, API fetch paths, business forms, inventory and financial views, Vite headers, and the test script declaration.
- Added `backend/tests/conftest.py`, `test_day5_security.py` and `browser_accounts.py`, plus the Day 5 browser suite and authentication helper. Updated the affected Day 1–4 backend and browser fixtures to use real authenticated sessions.
- Added `SECURITY.md`, `PERMISSION_MATRIX.md` and `THREAT_MODEL.md`. Updated `README.md`, `ARCHITECTURE.md`, `CHANGELOG.md`, `.env.example` and this progress log.

### Remaining work

- Establish and test distinct production database privileges, TLS and proxy rules, signing-key rotation, admin recovery, MFA, backup restoration and external audit retention. The shipped local database owner can alter audit controls.
- Validate return quarantine, release and disposal procedures with pharmacy quality staff before any use with real goods. Day 5 authorizes return posting and inspection separately. It records explicit return credits and held inventory in the demo.
- Reconcile unresolved legacy mixed-price layers from source documents. Opening receipts with incomplete evidence stay uncosted, and old orders without a known creator keep that historical gap.
- Complete shared-deployment threat review, cross-browser and accessibility verification, and concurrency and load testing beyond the local fixtures.

## Remaining MVP milestones

| Day | Two-hour focus |
| --- | --- |
| 6 | Validate a restricted staging deployment, recovery and audit retention, and quality controls for returns. |
| 7 | Run cross-browser, accessibility, and database performance checks. |
| 8 | Finish the demo narrative, validate a fresh setup, and package the portfolio release. |

## Administrator initialization and recovery

- The previous initializer replaced all schema errors with “Invalid username or password length.” Both reported usernames passed validation. The shared API model configuration stripped leading and trailing password whitespace before validation, so a password with 12 typed characters could fail the 12-character minimum. The original input was unavailable for replay.
- The CLI and password-setting API preserve password whitespace and share a 128-character cap and a 12-character minimum excluding leading and trailing whitespace. The Windows hidden prompt recombines UTF-16 surrogate pairs. Login and current-password verification keep their 1–128-character input bounds. Browser password fields defer length validation to the API so astral Unicode characters are counted consistently. Earlier versions stored trimmed passwords, so users of those accounts can continue with the trimmed password or reset it.
- The CLI reports field-specific errors, refuses an echoing password prompt, and supports an audited reset that revokes existing sessions in the same transaction. There was no schema change or data deletion.
- Verified the live API on port 8000 against the PostgreSQL connection in its process and matched it to the CLI target, database `piap` on `127.0.0.1:55432`. The live database had zero administrator accounts at the time of verification. The live database and API process were left intact.
- Migrated a fresh dedicated PostgreSQL database to head. Sandboxed Edge submitted the frontend sign-in form using the CLI-created administrator. A password with leading and trailing spaces and astral characters succeeded. After CLI reset, the old password and session returned HTTP 401, the new password returned HTTP 200, administrator navigation worked, the account ID was unchanged, and the reset audit entry was visible. CLI verification supplied generated passwords at the hidden-prompt boundary, so physical terminal input was not exercised.
- The production frontend build passed. An immediate backend suite rerun initially hit a persisted peer rate limit (34 passed, one HTTP 429 failure). The affected fixture now uses a distinct simulated peer per run, with the production limiter unchanged.
- Final backend suite passed all 36 tests. Its only warning was the existing Starlette TestClient deprecation. Noninteractive CLI launch correctly exited with status 1.

## Day 6 registration and account recovery

- Added responsive sign-up, verification and recovery forms with password visibility controls and matching-password validation. Applicants can check their account state from sign-in. Administrators can approve or reject verified applicants from Registration approvals and manage approved users through the existing role controls.
- Registration enforces case-insensitive username and email uniqueness and applies per-client throttling. Unverified, pending and rejected accounts receive no session or business-data access. Approval assigns Viewer. Purpose-specific token digests, expiration, account locking and session revocation protect verification and reset.
- Applied migration `0008` over `0007` on the dedicated PostgreSQL 17 verification database. Alembic reported no metadata drift. Reviewed the generated SQL in both directions. The upgrade adds nullable fields, constraints and a token table without rewriting account or business rows. The downgrade would discard registration metadata and tokens and was reviewed offline.
- All 38 backend tests passed. Registration tests exercised duplicate prevention, origin checks, registration throttling, expiry, resend, approval and rejection, denied access before approval, Viewer permissions, password reset, session revocation and concurrent single-use enforcement. The existing Starlette TestClient deprecation warning remains.
- The TypeScript and Vite production build passed. The registration and Day 5 authentication browser suites passed in Edge at 390 and 1440 pixels. The browser used the local outbox to complete email verification and reset.
- The local outbox is opt-in. SMTP delivery and shared-deployment configuration remain unverified. Tests and migration execution used the dedicated verification database. The separate Day 6 master prompt was unavailable in the supplied context and workspace.

## Day 6 staging, recovery and live demo verification

| Area | Actual result |
| --- | --- |
| Active migration | The configured demo database advanced from `0007` to `0008`. Alembic found no metadata drift. Before and after the upgrade, 36 existing table fingerprints and the existing administrator identity, password hash and active flag matched. The demo retained 768 commercial rows, 100,001 retail lines, 1,000 medicines, 50 suppliers and 2,000 batches. |
| Forecast preservation | Both existing artifacts retained their SHA-256 hashes. Day 3 forecast ZIP `E78F3567B102BA4CAF2E9F5AFAD1855CFCCE00554D752B197753A45965E885DE`. Day 4 demand JSON `4852A395A5AAB01F036405BC64FE66F536EFABB7CCAC5A2F3C090CEC784C405F`. The live forecasts endpoint returned HTTP 200 under the restricted login. |
| Runtime privileges | The live demo API runs with a schema-nonowning PostgreSQL login. Read and audit-append probes succeeded. All 12 disallowed operations were rejected on the demo, verification database and restored copy. The demo login had no account-table access in the separate verification database. The restricted suite exposed a missing legacy invoice reversal grant, corrected with column-level UPDATE on its return reference. |
| Backup and restore | Verified the `0007` archive in a fresh restore database across 38 tables and the `0008` archive across 39. All row counts and SHA-256 fingerprints matched and the audit trigger was enabled in both restores. The `0008` archive was 1,322,032 bytes. The backup plus source fingerprints took 3.29 seconds and restore plus comparison took 4.53 seconds on this host. A fresh restricted login also passed its probes on the recovered copy. The archives and manifests are private under `.local/day6-recovery`. |
| Audit | PostgreSQL denied audit rewrite, deletion, truncation, trigger disablement, explicit ID insert and sequence reset to the application login. An independently keyed HMAC checkpoint verified the sealed audit prefix and rejected a modified checkpoint. Audit events that accompany sensitive application changes remain transactional. Supplemental request logging can be unavailable during a database outage and reports its correlation ID locally. |
| Live registration and email | Sandboxed Edge at 390 px and 1440 px completed sign-up, verified the local outbox link, confirmed pending access denial, approved as an administrator, confirmed Viewer permissions, and reset the password against the migrated demo. The local outbox is file-based. No SMTP provider is configured and real email delivery was not tested. |
| Security and reliability | 40 tests passed using the actual restricted login. The owner-only repeatable seed test also passed. Owner-side security and reliability checks passed in a separate 10-test run. Results cover authentication and authorization, audits, purchase review, quarantine and return handling, token replay and expiry, grouped financial parity, liveness during a simulated database outage and readiness recovery responses. The existing Starlette TestClient deprecation warning remains. The dependency consistency check and frontend production build passed. |
| HTTPS staging | Checksum-verified Caddy 2.11.9 served the production frontend and proxied the API through loopback TLS 1.3. The test verified the CA and hostname, HSTS, CSP, Secure/HttpOnly/SameSite cookies, origin rejection, anonymous access denial, forecasts and logout. Staging account email returned HTTP 503 as configured. The local CA was supplied to the test client without installing a system trust change. |
| CI and Docker | Added GitHub Actions verification and manual Docker image packaging, API and web Dockerfiles, Compose, and the Caddy configuration. Parsed the workflow and Compose YAML and validated Caddy natively. GitHub-hosted execution and Docker image/Compose runtime are pending. The local repository has no Git remote, and this host has no Docker CLI or engine available. |

### Performance evidence

PostgreSQL grouping sets produce the portfolio, monthly, SKU and category retail totals in one aggregate query instead of four. Result parity passed for populated and empty periods. For six measured service calls after a warm-up against the same demo, the all-time financial median changed from 806.9 ms to 297.6 ms, and October 2026 changed from 353.4 ms to 65.2 ms. These are local service timings.

The HTTPS load mix exercised readiness, commercial dashboard, financials and forecasts. Percentiles include the first request on each worker connection.

| Concurrent clients | Requests | Errors | Requests/sec | Health p95 | Dashboard p95 | Financials p95 | Forecasts p95 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 0 | 5.8 | 2,056.0 ms | 32.9 ms | 520.0 ms | 15.9 ms |
| 4 | 128 | 0 | 18.2 | 96.1 ms | 86.0 ms | 588.5 ms | 206.4 ms |
| 8 | 256 | 0 | 20.3 | 254.9 ms | 372.7 ms | 1,173.1 ms | 565.9 ms |

A few connection starts exceeded two seconds. The largest observed financial request was 2,734.7 ms. This run used one Windows host, a synthetic dataset and a read-only mix after sign-in. It establishes local behavior at the tested concurrency. Sustained load, concurrent writes under TLS, remote PostgreSQL and capacity targets remain unverified.

### Remaining limits

- Run the Docker build and Compose startup on a container-capable host. Run GitHub Actions under an authorized remote repository.
- Integrate a real email provider when authorized. Configure protected off-host backup and audit retention, key rotation, and periodic recovery drills. The demonstrated restores were to separate databases on the same PostgreSQL instance.
- Shared certificate issuance, remote database TLS, multi-instance operations and operator-reviewed return procedures remain open. The original standalone Day 6 prompt was unavailable. This verification follows the supplied priorities and the Day 6 milestone recorded in this file.

### Day 6 follow-up · archive-only recovery and clean CI rehearsal

- Rechecked the active demo. Alembic reported `0008 (head)`, readiness returned HTTP 200, and the retained audit checkpoint verified 44 rows through ID 46. The live registration and local outbox evidence above remains the evidence for the current demo.
- Added an archive-only recovery path and executed it on an independent, SCRAM-authenticated PostgreSQL 17 instance. The pre-existing `0008` demo archive restored from its retained files in 4.07 seconds. All 39 table fingerprints and the audit trigger matched. A mismatched archive checksum was rejected before creating a target database.
- The independent restore passed Alembic metadata comparison and all 12 restricted-login denial probes. Five focused registration, recovery and reliability tests passed against the restored database using the restricted login.
- Rehearsed the database steps from the GitHub Actions workflow on a fresh local database. Migration and deterministic seeding succeeded, all 39 table fingerprints matched a fresh restore, and the runtime grants check passed. The full test split passed 40 runtime tests and one owner-only seed test. A separate seed smoke test confirmed that the existing PostgreSQL trigger reconciled 4,706 opening stock units and 46 costed receipts across two seed runs.
- These runs used local infrastructure. Hosted GitHub Actions, Docker runtime, real email delivery, off-host retention and sustained production-like load remain unverified. No original standalone Day 6 master prompt was available.

## Day 7 containerization, cloud design and operational readiness

| Area | Actual result |
| --- | --- |
| Host | Windows 11 build 26300. Docker Engine and CLI are unavailable. The WSL query failed and reported a missing registered class. The checksum-verified standalone Compose executable was blocked by Windows Application Control. No Windows feature, execution policy or security setting was changed. PostgreSQL 17 continued accepting local connections. About 198 GiB of workspace storage was free. |
| Containers | Added PostgreSQL 17 with persistent storage, first-run roles, a one-shot owner migration service, internal database networking, separate secret files, loopback Caddy, health dependencies, non-root API/web, resource caps and read-only model mounts. Parsed Compose and overlays and validated both Caddy configurations. Container builds, startup and volume/bootstrap behavior require a Docker-capable host. |
| Database and migration | A fresh PostgreSQL database reached `0008`, seeded 100,000 fictional retail rows, then upgraded to `0009` through the non-superuser migration owner. Alembic found no metadata drift. Reviewed downgrade SQL offline. All 12 runtime denial checks passed. The active demo remained at `0008`. |
| Regression tests | The final full runtime suite passed all 42 selected backend tests and the owner-only seed test passed separately. Five focused tests also passed when checking the staging readiness change. A separate owner-login test confirmed staging readiness denies the privileged account while liveness responds. The frontend strict TypeScript/Vite production build passed. An isolated npm ci installed 125 packages from the lockfile, and sandboxed Edge passed registration and recovery at 390 and 1440 pixels. The existing Starlette TestClient deprecation warning remains. |
| CI and supply chain | The clean native database rehearsal passed migrations, seeding, grants and regressions. The local Python environment passed pip check. Dependency installation from an empty Python environment is part of the hosted CI job. Added GitHub Actions scanning, JUnit and audit artifacts, and conditional image packaging after a Compose/TLS smoke job. PyPA audited 57 backend dependencies with zero known findings. npm audit reported zero findings. Local Gitleaks scanning of publishable files found zero leaks. Hosted GitHub Actions and Docker execution remain unverified. |
| Email | The controlled loopback SMTP integration accepted verification, approval, and password recovery messages. An injected temporary 451 response caused the queued message to retry. Expiry and single-use enforcement remained covered. Existing local file outbox tests passed. Real SMTP delivery, provider-side TLS and deliverability remain unverified. |
| Backup and recovery | A checksum-verified age executable sealed and recovered database archives through a local storage directory. A wrong ciphertext digest was rejected. The stored Day 6 audit checkpoint still verified 44 sealed events. No backups or audit events were uploaded externally. |
| Observability | Added administrator-only request and latency counters, process CPU and resident memory, pool usage, forecast availability and a backup status indicator. Logs can emit request templates, status and correlation IDs. Fixed a Windows native handle mismatch found by the SMTP/metrics regression. |
| Load | 5 and 10 clients completed 40-second phases. 25 clients completed 300.81 seconds with 7,205 mixed read requests, zero errors, 23.95 requests/s and 1,124.71 ms P95. All 10 sampled sign-ins succeeded. Peak API RSS was 164.3 MiB and the sampled database pool reached 10 checked-out connections. The 50-client phase was skipped given laptop and pool headroom. See the [load report](LOAD_TEST_REPORT.md). |
| Cloud | Compared single EC2 and EC2 with private RDS, plus Systems Manager or Secrets Manager, IAM, S3, CloudWatch, and Caddy ingress. Modeled roughly $34 and $36 per month respectively at the specified low-traffic sizes in us-east-1. The 4 GiB managed serving tier brings the modeled cost to about $48. No cloud resources were created. See [architecture and cost assumptions](CLOUD_ARCHITECTURE.md). |

### Deployment changes and next verification

- Backend and migration changes are in `backend/piap/account_mail.py`, `observability.py`, `registration.py`, `db.py`, `main.py`, `security.py`, `security_models.py`, `permissions.py`, migration `0009_account_mail.py`, and `backend/tests/test_day7_smtp.py`. The frontend email status rendering is in `frontend/src/AccountForm.tsx`.
- Deployment files include the API and web Dockerfiles, Compose core and SMTP/cloud overlays, Caddy settings, PostgreSQL initialization, runtime and reporting SQL, environment templates, `.gitattributes`, and `.github/workflows/piap.yml`. Operational scripts include `migrate.py`, `staging.py`, `backup_restore.py`, `retain_backup.py`, `load_sustained.py`, and `verify_staging.py`.
- Follow the [operations runbook](OPERATIONS_RUNBOOK.md) for launch and shutdown, [recovery guide](DISASTER_RECOVERY.md) for protected backups, and [Docker staging notes](deployment/README.md) for setup. The native demo remains on loopback.
- Day 8 priorities are an authorized Linux container build and browser run, a hosted GitHub Actions run, a consented real SMTP delivery check, and an off-host recovery drill with an approved destination and separate keys. Review load and pool headroom before increasing concurrency. Cloud deployment needs authorization and a confirmed budget.

Additional verification

- Windows reported 12 logical processors, 11.71 GiB usable RAM, 1.81 GiB free during inspection and 198.1 GiB workspace free. Both the WSL and Virtual Machine Platform features were disabled. A hypervisor was present, while WMI reported firmware virtualization and SLAT as false. Docker-capable host prerequisites remain unresolved. Local listening sockets checked were loopback-only.
- A native Day 7 staging instance negotiated TLS 1.3. The client checked the CA and hostname, HSTS/CSP, Secure/HttpOnly/SameSite cookies, origin rejection, anonymous access denial, forecasts, and logout. The SMTP-disabled staging endpoint returned the expected HTTP 503 for account recovery.
- Published and decrypted an age-encrypted `0009` bundle, then restored it to a fresh database. All 40 table fingerprints and the audit trigger matched in 5.48 seconds. A missing storage destination produced a nonzero exit and a failed backup marker.
- The optional reporting database role read all 768 monthly commercial records and lacked both identity reads and commercial writes. The active demo still returned HTTP 200 on `0008` and both forecast SHA-256 hashes matched Day 6.


## Day 8 release candidate verification

| Area | Result |
| --- | --- |
| Candidate and application audit | Prepared v1.0.0 API and frontend metadata and aligned catalog, batch and inventory write controls with effective permissions. The Viewer browser checks cover hidden write controls. Existing API authorization remains authoritative. |
| Backend and browser QA | 42 restricted-runtime tests and one owner-only seed test passed. The PostgreSQL privilege probe denied all 12 forbidden operations. Strict TypeScript and the Vite production build passed. Sandboxed Edge passed the operations, intelligence, commerce, security and registration suites on the isolated demo. |
| Active demo and upgrade rehearsal | The active demo runs on 0008. Its pre-upgrade archive restored in 3.50 seconds and verified all 39 tables and the audit trigger. The restored copy upgraded to 0009 with no Alembic drift and preserved all 38 existing data-table fingerprints, including all three account rows. It retained 1,000 medicines, 50 suppliers, 2,000 batches, 768 commercial rows and 100,001 retail rows. All-time synthetic retail reconciliation yielded USD 11,335,862.72 and 449,488 booked units. Both forecast artifacts were retained. |
| Screenshots | Captured and visually reviewed 21 genuine Edge PNGs from an isolated synthetic database. Verified 17 desktop and four mobile images, dimensions and absence of EXIF, author and comment metadata. Audit actor and resource identifiers are masked. [Gallery](documentation/SCREENSHOTS.md) |
| Repository | Reviewed the source listing, dependency manifests, ignore rules, environment template, staging configuration, and Actions workflows. Gitleaks 8.30.1 found zero leaks across 167 publication-candidate files. Git history contained zero commits and the workspace had no configured remote. PyPA and npm audits reported zero known dependency findings. |
| Documentation and portfolio | Finalized the README and release notes, eight role-specific résumé sections, 46 technical interview questions and answers, three- and five-minute demo scripts, recording instructions, known limitations and the v2.0 roadmap. [Release notes](RELEASE_NOTES.md) · [Career portfolio](CAREER_PORTFOLIO.md) · [Interview guide](INTERVIEW_GUIDE.md) · [Demo scripts](DEMO_SCRIPT.md) |
| Deployment boundaries | Docker runtime, hosted Actions, real SMTP delivery, off-host retention and AWS deployment remain pending. Publication and licensing require an owner decision. [Local startup](OPERATIONS_RUNBOOK.md#restart-this-windows-demo) · [GitHub publication steps](CONTRIBUTING.md#github-publication-after-approval) |

After the interrupted session, restarted the loopback API and frontend using the existing restricted runtime credentials and forecast paths. The active 0008 demo returned HTTP 200 for readiness and HTTP 401 for anonymous dashboard access.

## Phase 1 publication review

- Verified the GitHub connector account as rohit-13codes. The target repository was not accessible to the connector. GitHub CLI and local Git author configuration were absent. The initial local branch was master with no commits, and there were no remotes.
- Reviewed 168 candidate files, all 21 screenshot paths and repository exclusions. The candidate contains synthetic seed generators and synthetic demo screenshots. Gitleaks reported zero findings. No earlier commits existed to scan.
- Reviewed licensing metadata for 57 pinned Python packages and 172 npm lockfile entries. Added notices for the adapted shadcn/ui component and the Lucide and Feather icons. MIT is proposed for PIAP source, and redistribution of bundled dependencies requires separate review.
- The active demo migration remains 0008. GitHub publication, project licensing and v1.0.0 release publication await owner approval.
