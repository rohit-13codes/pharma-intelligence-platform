# PIAP technical interview guide

## Project explanations

**30 seconds.** PIAP is an independent, AI-assisted pharmaceutical operations portfolio project. It connects batch inventory, purchasing, sales, forecasting and financial reporting through React, FastAPI and PostgreSQL. Each stock-affecting transaction can be traced to its batch, cost evidence and responsible user.

**One minute.** PIAP has 1,000 medicines and 100,000 seeded historical retail lines. PostgreSQL enforces stock and cost-layer integrity. FastAPI enforces role permissions. React exposes expiry, invoices, purchasing, forecasts and exports. Offline models are evaluated chronologically. I verified database migrations, browser workflows, a local workload and encrypted recovery. These measurements describe a fictional dataset on one local host.

**Three minutes.** Show the monthly commercial dashboard and explain why it stays separate from retail transaction data. Open a batch and trace a sale through first-expiry-first-out allocation and its receipt costs. Show an independent purchase approval, then open the audit event. In forecasting, explain validation-based selection and the untouched holdout. Compare a stock recommendation with its sellable stock, lead time and inbound inputs. Close with restricted PostgreSQL privileges, native TLS, the encrypted restore, and the 25-client local run. Distinguish the deployment gates still open.

## Architecture and operations

1. **What problem does PIAP solve?** It helps explain how a sale changes stock and cost and why an item needs replenishment, with the evidence in one place.
2. **Why independent commercial and retail series?** The 768 commercial rows are monthly product-market aggregates. Individual retail events drive operational finance and inventory analysis.
3. **How is the application organized?** React calls FastAPI through Vite or Caddy. SQLAlchemy queries PostgreSQL. Alembic and the offline trainers have separate entry points.
4. **Why FastAPI?** Typed validation and OpenAPI define the HTTP contract. Authentication dependencies apply consistent checks before protected handlers.
5. **How are REST endpoints modeled?** Reads use resource paths, filters and pagination. Writes create resources or transition state. Conflicts and permissions have distinct status codes.
6. **Why PostgreSQL?** PIAP uses exact numeric types, foreign keys, repeatable-read reports, row locks, advisory locks and structured audit fields.
7. **How is the database normalized?** Medicines, batches, suppliers and order headers have separate tables. Relationship, allocation and event tables capture many-to-many or changing data.
8. **Why use Alembic?** It makes schema change reproducible. The candidate rehearsed 0009 on a restored 0008 copy and compared the original tables.
9. **How does PIAP prevent overselling?** It locks medicine rows before examining eligible stock and commits the stock and sale changes together.
10. **What is FEFO?** Eligible manufactured, unexpired lots are sorted by expiry date and batch number. Earlier expiries are consumed first.
11. **Why use receipt layers?** Two deliveries to one lot can carry different costs. Individual allocations retain the cost of the layer they consumed.
12. **What happens when a receipt is retried?** The receipt key and payload identify the prior operation. A changed payload under an existing key conflicts.
13. **How is a purchase independently reviewed?** A reviewer needs the purchase approval grant and must differ from the recorded order creator. The decision and actor are stored in the transaction.
14. **How are returns handled?** Returned stock enters quarantine. Authorized inspection can release eligible units or record disposal at original cost when known.
15. **How do invoice allocations reconcile?** Discounts and taxes are rounded to USD cents. Differences of cumulative rounded amounts make allocation totals match the header.
16. **How do returns affect finance?** They credit original net revenue and reverse attributable COGS on the return date. Quarantine valuation remains separately visible.
17. **What happens when COGS is unknown?** The API shows affected full cost and margin as unavailable and retains evidence of covered costs or missing events.
18. **How does ABC work?** SKUs are ordered by trailing 365-day revenue and classified by cumulative contribution using the 80% and 95% thresholds.
19. **How does XYZ work?** It classifies the ratio of daily sample standard deviation to mean over 90 days. Zero-demand and inadequate-history cases are distinguished.
20. **How is safety stock estimated?** The baseline rounds up 1.645 times the daily sample standard deviation times the square root of lead time.
21. **How is the reorder point used?** Lead-time demand plus safety stock sets the reorder point. Suggested quantities also use the review period and eligible inbound stock.
22. **Does a shortage signal give an exact stockout date?** It compares physical sellable stock with projected lead-time demand. The result depends on observed demand and supplier assumptions.

## Analytics and forecasting

23. **What exploratory analysis is available?** Retail trend, seasonality, top SKUs, data quality, and outlier checks. Duplicate values may represent distinct rows with distinct references.
24. **What features does the aggregate trainer use?** Lags of 1, 7, 14 and 28 days, trailing means over 7 and 28 days, and weekly and annual calendar terms.
25. **Why use a naive baseline?** Repeating the last observed value exposes when model complexity adds little value on stable synthetic demand.
26. **How did you avoid leakage?** Each forecast has a chronological origin. Recursive forecasts use prior inputs and their own earlier predictions rather than future actuals.
27. **How were models selected?** The aggregate pipeline selects the lowest validation MAE for each scope and horizon. The rolling pipeline selects across three windows and saves a fourth for testing.
28. **What are MAE, RMSE, and WAPE?** MAE averages the absolute daily errors. RMSE weights larger errors through squaring. WAPE divides total absolute error by observed units and is undefined if the total is zero.
29. **What result can you quote precisely?** The selected portfolio 7-day moving average recorded 47.62 daily-unit MAE and 7.94% WAPE on the synthetic holdout.
30. **What is intermittent demand here?** Some items sell on only a fraction of days. PIAP evaluates eligible SKU histories and adds SBA when the average inter-demand interval warrants it.
31. **How do Croston and SBA differ?** Croston estimates positive demand sizes and arrival intervals separately. SBA scales the ratio to correct bias. The SKU trainer evaluates SBA with smoothing 0.1.
32. **Why train offline?** It avoids fitting during API calls, supports versioned evaluations, and lets the API read saved predictions without deserializing estimators.

## Security, delivery, and reliability

33. **How does registration work?** The applicant verifies the link and password, waits for administrator approval, and receives Viewer access after approval.
34. **Why Argon2id?** It is a memory-hard password hash. PIAP pairs it with throttling and stores hashes rather than reusable passwords.
35. **How are sessions protected?** Short-lived signed access tokens bind to server-side sessions. Refresh secrets rotate, reuse revokes the session family, and reset revokes existing sessions.
36. **Where is authorization enforced?** API policies and action-specific checks guard each protected request. Frontend controls mirror the effective grants for the signed-in user.
37. **What does an audit checkpoint protect?** It seals a prefix of committed events. Separate key and checkpoint retention helps detect changes by someone able to alter the database.
38. **How are imported spreadsheets handled?** The service enforces limits, rejects formulas, previews through rollback, and commits normalized rows in one transaction.
39. **How are the containers designed?** PostgreSQL stays internal. The migration job uses the schema owner, while the API uses a restricted login. Caddy and the API use non-root containers.
40. **What has CI verified?** Local rehearsals ran migrations, privilege probes and regressions. The workflow defines those gates plus scanning, frontend build and a container smoke test. Hosted results are pending.
41. **How did you optimize financial queries?** PostgreSQL grouping sets replaced four aggregate queries. Measured local all-time median service latency decreased from 806.9 ms to 297.6 ms.
42. **What load result is supported?** A paced local 25-client read workload recorded 7,205 successful requests, 23.95 requests per second and 1.12 seconds P95. The database pool reached 10 active connections.
43. **How would you recover a database?** Check the archive digest, decrypt it in an isolated location, restore a new database, compare fingerprints, reapply runtime privileges and verify the app before promotion.
44. **What cloud design did you propose?** A small EC2 portfolio demo with encrypted storage, Caddy and separate operator credentials. Private RDS is the managed alternative and S3 could retain approved encrypted backups.
45. **How did AI assistance fit into the project?** AI supported implementation and review. I validated the source, queries and documentation against repeatable tests and kept measured results separate from estimates.
46. **What remains before shared deployment?** Container and hosted CI verification, external SMTP and retention, wider security validation, stronger tenancy boundaries and real-world data and quality-system review.
