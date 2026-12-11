# PIAP career portfolio

PIAP is an independent, AI-assisted portfolio project built around fictional pharmaceutical sales and operations data. The bullets describe implemented project work and measured local tests.

## Data Scientist

- Built demand forecasts for a 1,000-SKU synthetic retail dataset with 100,000 historical sale lines. Compared aggregate models on chronological validation and held-out windows using MAE, RMSE and WAPE.
- Evaluated rolling-origin portfolio, category and SKU demand forecasts. Applied SBA to eligible intermittent series and documented the limits of conclusions drawn from synthetic data.

## Data Analyst

- Created commercial and retail dashboards with distinct reporting grains. Analyzed 768 monthly commercial records and 100,000 seeded retail lines using PostgreSQL, SQLAlchemy and React.
- Reconciled purchase cost, net sales, return credits and margin. Preserved unknown costs as unavailable and surfaced coverage instead of estimating unsupported gross profit.

## Machine Learning Engineer

- Implemented an offline Python and scikit-learn pipeline with demand lags, trailing averages, calendar features, baselines and reproducible tree models.
- Published versioned forecast artifacts for FastAPI inference-free serving and used chronological evaluation to separate selection from final testing.

## Python Developer

- Built a FastAPI backend with SQLAlchemy, Alembic and PostgreSQL for catalog, FEFO inventory, invoices, purchasing, imports, reporting and identity management.
- Implemented Argon2id, rotating refresh tokens, scoped permissions and audited account approval. Exercised the isolated SMTP queue against a controlled receiver.

## Software Developer

- Built a React and strict TypeScript interface for batch inventory, forecasts, purchasing, dashboards and report downloads.
- Integrated FastAPI and PostgreSQL, then validated critical desktop and mobile workflows with sandboxed Edge and automated backend regression tests.

## Pharma IT Engineer

- Modeled fictional lot tracking, FEFO sales, expiry exposure, return quarantine and receipt-layer costing with PostgreSQL transaction locks and audit events.
- Implemented independent purchase approval and constrained release or disposal of returned items in a single-location demonstration.

## Data Engineer

- Designed PostgreSQL tables and Alembic migrations for commercial records, retail events, invoices, stock movements, cost layers, suppliers and audit history.
- Built CSV/XLSX validation and atomic imports. Replaced four financial aggregation queries with a PostgreSQL grouping-sets query and reduced the measured local all-time median from 806.9 ms to 297.6 ms.

## Junior Cloud or DevOps Engineer

- Prepared a Compose and Caddy staging design with separate PostgreSQL owner/runtime credentials, file-based secrets, readiness checks and native loopback TLS 1.3 verification.
- Rehearsed encrypted backup restoration across 40 tables in 5.48 seconds and measured 7,205 requests at 25 concurrent clients with zero errors in a controlled local run.

Use [release evidence](RELEASE_NOTES.md) when describing test counts or benchmarks. Docker builds, hosted GitHub Actions, real email delivery and AWS deployment are pending. The project makes no claims about employment, customers or clinical outcomes.
