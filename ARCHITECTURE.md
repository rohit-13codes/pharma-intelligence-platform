# Architecture

```mermaid
flowchart LR
    Browser[React dashboard] -->|Same-origin API requests| Proxy[Vite development proxy]
    Proxy --> API[FastAPI endpoints]
    API --> Service[SQLAlchemy analytics queries]
    Service --> DB[(PostgreSQL 17)]
    Alembic -->|Versioned DDL| DB
    Seeder -->|Transactional inserts| DB
```

- `frontend/src` holds the dashboard, typed API client, shadcn/ui component source, Tailwind styling, and Recharts visualizations.
- `backend/piap/main.py` exposes the database health check and the dashboard endpoint. The analytics module owns the response schema and aggregation logic. Each dashboard request uses a single read-only repeatable-read transaction so totals and charts share a consistent snapshot.
- `backend/piap/models.py` maps the relational schema. `backend/migrations` is the schema history. The seed command creates demo records in one transaction and handles conflicting keys without overwriting existing data.
- The local application binds to loopback. Authentication and authorization are enabled. Shared deployment requires validation of the TLS proxy and runtime database privileges.

## Database

| Table | Grain | Key |
| --- | --- | --- |
| products | One portfolio product and therapeutic area | SKU |
| markets | One market | Market code |
| monthly_sales | One aggregate per product, market, and calendar month | Month, SKU, market code |

Sales have foreign keys to both dimensions, nonnegative sales constraints, and a first-of-month date constraint. Revenue uses fixed-precision USD and is returned as decimal strings in JSON.

## Dashboard contract

`GET /api/dashboard` accepts `months=3|6|12` and an optional `market` code. The selected period ends at the latest available month in scope. Months inside the window without sales carry zero revenue. The revenue KPI, revenue trend, and therapy breakdown cover the same period. Product rankings return up to ten SKUs ordered by revenue. An active product or market has positive unit sales. Revenue growth compares the current window to the immediately preceding window of the same length and is unavailable when prior revenue is missing or zero. The health endpoint checks the live database connection.

The fictional sales use stable pseudorandom variation, distinct product prices and market volumes, seasonal effects, and a growth trend. The dataset spans January 2024 through December 2025 and contains 768 sales rows, eight products, four markets, and five therapeutic areas.

## Business operations

The `operations_models`, `operations_schemas`, and `operations` modules own business persistence, input validation, and API endpoints. Alembic revision `0002` adds these tables alongside the existing analytics schema.

| Table | Grain |
| --- | --- |
| `medicines` | One catalog SKU with lifecycle status, current purchase and sale prices, and reorder level |
| `suppliers` | One supplier code and contact profile |
| `supplier_medicines` | One approved purchasing relationship per supplier and SKU |
| `batches` | One globally unique lot, its dates, and the quantity on hand |
| `stock_movements` | One receipt, disposal, or sale allocation against a batch |
| `sale_records` | One historical sale line or one sale allocation linked to a live stock movement |

Stock writes lock the medicine row before reading and changing the relevant batch balances. PostgreSQL serializes competing stock writes for that SKU. A sale allocates by expiry date and then batch number, commits all movement and sale rows together, and rolls back completely when sellable stock is insufficient. SQL constraints enforce nonnegative batch balances and consistent batch and supplier relationships. Expiry uses UTC dates, and a batch remains eligible through its expiry date. Expiry windows are cumulative and include only lots with positive stock.

Inventory shows physical units, expired units, and units eligible for sale on active medicines. Current sellable valuation multiplies those units by the catalog purchase price in USD. That is a replacement-cost estimate. Receipt cost is stored separately for supplier spend. Low stock is positive sellable stock at or below its reorder level. Out of stock is zero sellable units for an active SKU. Supplier on-time rate uses actual receipt dates versus expected UTC dates and excludes unscheduled receipts.

Retail sales and historical sale imports are operational records. The Day 1 dashboard continues reading its independent monthly commercial aggregates. All stock workflows are limited to one location, and the API is intended for the local demo deployment.

## Day 3 retail analytics

The Day 3 router serves `/api/intelligence/categories`, `/analytics`, `/quality`, `/inventory`, `/insights` and `/forecasts` under the same prefix. SQLAlchemy binds category, SKU and date filters. Retail sales, data-quality and inventory queries use read-only repeatable-read PostgreSQL snapshots. Pydantic response contracts live in `intelligence_schemas.py`. The data model remains at Alembic revision `0002`.

| Metric | Definition |
| --- | --- |
| Retail revenue and units | Sum of quantity × recorded unit price in USD and sum of quantities in `sale_records`. A POS sale split across batches contributes each allocation once. Retail and commercial aggregates are reported independently. |
| Reporting window | The last 1–24 completed UTC calendar months. The first full month is inferred from the earliest retail sale date. Interior months with no matching sales carry zero. |
| Growth | 100 × (current revenue ÷ prior revenue − 1). Monthly comparisons use the immediately preceding month and the same month a year prior. Annual rows cover complete calendar years intersecting the selected window. Growth requires inferred coverage for both periods and a positive prior total. |
| Category and SKU rankings | Categories use the current medicine catalog. Top medicines rank by period units. Slow movers rank from lowest units, including zero-sales active medicines. Ranked SKUs with sales can include inactive medicines. SKU breaks ties. |
| Covered gross margin | Use sales linked to an inventory movement whose batch has one consistent recorded receipt price. Sum covered revenue minus units × receipt cost, then divide by covered revenue and multiply by 100. Report covered lines and revenue with the margin. Imported sales and mixed-price batches have no attributable unit cost in this schema. |
| Data quality | Count nulls, duplicate reference keys and extra rows with matching date, SKU, quantity and price. Matching attributes can be legitimate separate sales or batch allocations. Preserve the rows. |
| Descriptive stats and outliers | Pandas summaries for per-line units, USD sale price and daily units. Flag observations outside Q1 − 1.5 × IQR or Q3 + 1.5 × IQR for each series. Flagging leaves all observations in the analysis. |
| Seasonal demand | Mean daily retail units by UTC weekday or month of year, including zero-sale dates from the beginning of retail history through the last completed day. Show sample days to expose unequal coverage. The EDA page responds to category and covers the full recorded history. |

## Inventory intelligence and recommendations

All policy rows cover active catalog SKUs at one location. The inventory snapshot uses current batches and UTC expiry dates. A batch is sellable through its expiry date. Near expiry includes today's date through 30 days ahead. Demand windows end yesterday UTC and include zero-sale days. Recorded sales are a proxy for demand.

| Metric or signal | Formula and interpretation |
| --- | --- |
| ABC | Sort descending by 365-day retail revenue with SKU as tie-breaker. Use cumulative share before the SKU. Below 80% is A, below 95% is B, and the rest or zero revenue is C. |
| XYZ | 90-day daily sample standard deviation divided by mean units. X ≤ 0.5, Y > 0.5 and ≤ 1, Z > 1. Zero mean or inadequate portfolio history is unclassified. |
| Physical turnover | 90-day operational units issued by sale divided by mean of the 90 daily closing physical balances. Reconstruct balances from current stock and signed receipts, sales and disposals. Same-day movements are reversed out of the historical window. Imports without stock movements do not enter the numerator. This is a unit turnover ratio and includes expired physical stock in the denominator. |
| Expired stock value | Currently expired on-hand units × current catalog purchase price, a replacement-cost estimate. |
| Expiry disposal cost | Sum of disposed units × attributable batch receipt price for disposals after the lot expiry date in the last 365 complete days. Report the count of disposed units with known cost and the total disposed units. The disposal reason is inferred from dates because the ledger has no reason code. |
| Safety stock and reorder | Safety stock = ceil(1.645 × sample daily standard deviation × sqrt(14)). Reorder point = ceil(14 × mean daily units + safety stock). This is a nominal one-sided 95% normal approximation with fixed lead time and independent daily demand. |
| Order target and purchase | Target = ceil((14 + 30) × mean daily units + safety stock). If mean demand is positive and on-hand sellable units are at or below the reorder point, suggest max(0, target − sellable units). Use a 14-day lead time and 30-day review cycle. Purchase quantity assumes no inbound stock, backorders, pack rounding or future lot expiration adjustments. |
| Shortage, excess and dead stock | Shortage is positive mean demand with stock below expected 14-day demand. Excess is positive mean demand with on-hand above the order target. Dead stock is sellable quantity and zero recorded sales in 90 days. Recent listing dates, lost demand and promotions are unavailable. |
| Demand increase | For a category, compare the selected 30-day forecast total to its previous 30 days of actuals. Recommend review if relative growth is at least max(5%, selected model's 30-day validation WAPE). Forecast history must end yesterday UTC. This is a screening heuristic. |

The insights service assigns high priority to shortage, replenishment with a shortage and near-expiry alerts. Medium priority covers other replenishment, excess, dead stock and demand increases. The service is advisory and does not place orders. Inventory summary counts apply after category, search and class filters and before the status filter. Insight counts apply after category, search and priority filters and before the type filter.

## Forecasting lifecycle

The offline trainer queries PostgreSQL for daily retail units. It prepares one portfolio series and one per catalog category, zero-filling dates between the first and last observed complete portfolio day. An eligible series spans at least 360 days, has at least 90 positive-demand days in training and positive actual demand across the validation window. Forecasts are independent by scope and horizon, so category totals and horizon prefixes can differ from the portfolio and longer-horizon forecasts. Per-SKU forecasting and uncertainty intervals are future work.

Naive repeats the last observed day. Moving Average recursively uses the trailing 28 days. Linear Regression, Random Forest and Gradient Boosting use lags of 1, 7, 14 and 28 days, trailing means over 7 and 28 days, and sine/cosine calendar terms for weekly and annual cycles. Trees use bounded depth and a fixed random seed. The forest runs single-threaded. Fit the models on aggregate series rather than a wide SKU-by-day feature matrix. [scikit-learn lagged forecasting example](https://scikit-learn.org/stable/auto_examples/applications/plot_time_series_lagged_features.html)

Training uses the earliest observations. Validation covers the penultimate 90 days, and the final 90 days are held out for testing. Each split is forecast recursively from its fixed origin, feeding back predictions and clipping negative estimates to zero. The test fit uses training plus validation history. The UI awards each scope and horizon to the candidate with the lowest validation MAE, keeping Naive on ties. Test results remain retrospective. Forecast candidates are refit on all observed history after evaluation. The 7- and 30-day evaluations use the first 7 and 30 days after each origin.

MAE is the mean absolute daily error in units. RMSE is the square root of mean squared daily error in units. WAPE is 100 × sum of absolute errors ÷ sum of actual units. Bias is 100 × sum of (forecast − actual) ÷ sum of actual units. WAPE and bias are unavailable when the actual total is zero.

Training atomically publishes a local ZIP with a versioned JSON report and fitted scikit-learn estimators serialized with joblib. Baselines are deterministic rules. The API caches the JSON report by artifact file metadata and never deserializes the fitted estimators. Use separate artifact paths with separate databases. Stale forecasts remain viewable with a freshness warning, and stale forecasts are excluded from demand-increase recommendations.

## Day 4 commerce and ledger

Revision `0003` adds invoices, allocations, reversals, purchase orders and lines, status events, keyed goods receipts and movement links, historical sale cost evidence, imported receipt links and import-run history. It extends the stock ledger with a positive `return` movement. Revision `0004` adds partial returns and their ledger links, plus indexes for sale-date reporting and batch receipt cost lookup. Revision `0005` adds configured supplier lead days. The downgrades guard against removing Day 4 records.

Invoice posting locks all affected medicine rows in SKU order. Each item allocates from unexpired, manufactured batches by expiry date and then lot number. Sale movements, retail records and cost snapshots share the invoice transaction. A sale allocation remains one retail record regardless of invoice size. Partial returns reference the original allocation, restore its batch balance and credit the cumulative proportional net and tax rounded to cents. Full reversal is available before any partial returns. A returned expired lot remains physically visible and ineligible for sale. The return workflow assumes the operator has determined goods can be restored to demo stock.

Purchase orders progress Draft → Pending → Approved → Ordered → Partially Received → Received. One receipt may complete an order directly from Ordered. An order can be cancelled before its first receipt. Status events are append-only. Receipts lock the order and medicine rows and validate outstanding quantity, lot dates and supplier links. A receipt key is unique within the order. Repeating that key and its content returns the current order, and a conflicting reuse returns HTTP 409. Purchase expenditure is recognised when goods are received. Supplier on-time rates use scheduled stock receipt lines as the denominator, and mean actual lead time uses PO-linked receipt lines dated from marking the order as Ordered.

The import endpoint caps raw multipart and file bytes, checks ZIP expansion and spreadsheet structure, disables Excel links and rejects formula cells, then applies Pydantic validation. Imports serialize through a PostgreSQL advisory lock. Database constraints catch conflicts with concurrent writes. Preview runs the same validations and rolls back the proposed rows. Commit records a digest of normalized input, while row keys also prevent duplicate inserts in edited or differently formatted files. CSV downloads escape formula-leading text and XLSX writes textual cells as literal strings.

## Day 4 financial measures

| Measure | Definition |
| --- | --- |
| Invoice net and total | Subtotal is quantity × unit sale price. Discount is the subtotal × configured percentage, rounded half up to USD cents. Tax is applied to discounted net and rounded half up. Invoice total is net plus tax. Allocation amounts use differences of cumulative rounded amounts, so the allocations reconcile to the invoice. |
| Retail revenue and return impact | Net-of-discount amounts excluding tax. Legacy and imported lines contribute recorded quantity × unit price. Returns subtract the credited amount on the return date. The return impact shows those credits as positive USD. Day 1 commercial aggregates are queried separately. |
| Cost of goods sold | Quantity × attributable receipt unit cost minus returned cost. New invoices save the observed single-price batch cost at sale time. Historical imports may carry a sourced actual unit cost. A batch with no observed receipt price or multiple receipt prices is ambiguous. Affected groups show unavailable total COGS and retain a covered-cost subtotal and event count. |
| Profitability | Gross profit is net revenue minus complete COGS. Gross margin is 100 × gross profit ÷ positive net revenue. Groups use SKU and current catalog category. |
| Purchase expenditure | Quantity × actual recorded receipt unit cost on the UTC receipt date. Includes operational, PO and imported receipts. |
| Inventory valuation | Current physical units × attributable receipt unit cost, including expired stock still on hand. The total is unavailable if any stock has unidentified or mixed cost. The legacy Inventory screen and the inventory report also show a separately named catalog replacement-cost estimate. |
| Expiry loss | Quantity disposed after the batch expiry date × attributable cost, on the UTC disposal date. Expired inventory still on hand belongs to inventory exposure. Disposal reason is inferred from the recorded dates. |
| Monthly summaries | Actual UTC transaction months appearing in the selected period. Include net retail revenue, sale costs and return credits, receipt expenditure and expiry disposal. Date filters apply inclusively and may bound a partial month. Inventory valuation uses the current stock snapshot. |

## Day 4 forecasting and replenishment

The separate JSON artifact contains 30-day rolling-origin comparisons and projections. Three consecutive historical windows select the lowest pooled MAE, followed by an untouched fourth window for held-out reporting. Every prediction uses history strictly before its origin. The portfolio and categories compare last-day naive, the previous 28-day mean, and a seven-day seasonal naive. A SKU is eligible with at least 90 days and 12 positive-demand days before the first evaluation window. SKU coverage begins at its first observed sale. All series end at the last observed completed portfolio day, with internal gaps treated as zero demand. SKU candidates include Syntetos–Boylan approximation (SBA) with smoothing 0.1 when training average demand interval is at least 1.32 days. Demand-size CV² uses positive-demand days. MAE, RMSE, WAPE and bias use the existing forecasting definitions.

Stock policy keeps its trailing-sales demand estimate and 30-day review cycle. Lead time uses the shortest configured value across linked suppliers or a fallback of 14 days. The inventory position for purchase suggestions adds remaining Ordered and Partially Received quantities expected from today through the lead-time cutoff. Overdue orders are excluded. Shortage flags still use physical sellable stock. The separate Day 3 forecasts and saved model outputs remain readable.

## Day 5 security, approvals and stock integrity

Revision `0006` adds users, roles, permissions, join records, sessions, refresh digests, login counters and audit events. The migration seeds permissions without creating a user. Revision `0007` adds creator and approval records, return quarantine, receipt layers and movement-to-layer attribution. The migrations preserve earlier business records and reject downgrades that would discard Day 5 activity.

The global FastAPI dependency checks each resolved endpoint against its permission policy. Missing policies deny access. The health endpoint, login, refresh and revocation are available without an access JWT. Authentication endpoints validate the configured Origin. The access JWT binds to a live, active PostgreSQL session. Cookie-authenticated state changes require an allowed Origin. Browsers keep session credentials in HttpOnly cookies. Reading an authenticated user's permissions queries role membership and grants on each request. See the [permission matrix](PERMISSION_MATRIX.md) and [security guide](SECURITY.md).

Purchase transitions lock the order and check the action-specific permission. Approval and rejection record the verified actor and timestamp in the same transaction as the new order status. A separate user must decide Day 5 orders. An approved return creates a held record with the source sale movement and original cost. Final release adds sellable units and a traceable cost layer. Disposal records a stock disposition while held units stay outside sellable balances. Validated disposition requires an authorized inspector, condition, and timestamp. Audit logging uses a server-generated correlation ID shared with the response. Business audit fields use explicit allowlists. The database trigger blocks ordinary UPDATE, DELETE, and TRUNCATE on audit storage.

A receipt trigger captures the cost layer for every inventory receipt, including PO, legacy receipt, import and seed paths. New sale and disposal movements consume layers in insertion order within the FEFO-selected batch. An invoice spanning two receipt prices records separate allocations and reconciles to the invoice total. Intact historical lots with complete receipt balances retain receipt-specific costs. Reconciled single-price balances get one opening layer. Mixed-cost or incomplete legacy balances that cannot be allocated from evidence carry an unknown opening cost. Existing invoice allocations retain their booked costs.

Return credits reverse net revenue and original COGS on the return date. Pending quarantine has a separate valuation. Release transfers that valuation into sellable stock. Quarantine disposal records a separate loss at original unit cost when known. Expiry disposal totals can include a quarantined disposal after the lot expiry date, so those two loss totals can overlap. Blank costs stay unknown through the full movement chain.

## Runtime and recovery boundary

The API uses a deployment-specific PostgreSQL login with explicit table-level grants and timeouts. An owner-only path applies Alembic and grants, creates database snapshots, and signs audit checkpoints. Caddy terminates loopback HTTPS and serves the built React assets. The API and forecasting artifacts stay behind that proxy. A health probe checks schema access while a separate liveness probe responds without PostgreSQL. Financial reporting uses one PostgreSQL grouping-sets aggregation for the portfolio, month, SKU, and category.

## Day 7 deployment topology

Compose separates the one-shot migration owner from the non-root API process. PostgreSQL stays on a private network and Caddy publishes only HTTPS on loopback in staging. Models are mounted read-only. Docker secrets are consumed as files. An optional SMTP worker claims queue entries with PostgreSQL row locks; expiring account link tokens are derived from the queue ID and a separate secret. The operations endpoint exposes local process health and bounded counters to audit-authorized operators.

## Release candidate boundaries

The candidate schema head is 0009. The migration adds only the SMTP queue and its scheduling index; the active demo can operate with local outbox delivery on 0008. Backup restoration to an isolated target and table-fingerprint comparison precede the active upgrade decision. See [release evidence](RELEASE_NOTES.md) and [known limitations](KNOWN_LIMITATIONS.md) for production boundaries.
