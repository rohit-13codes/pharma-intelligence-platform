# PIAP development instructions

- Keep changes focused on the active milestone and preserve unrelated work. Ask before irreversible or destructive operations, including database downgrades that discard data.
- Use Python 3.13, FastAPI, SQLAlchemy and Alembic for the API and persistence. Keep API contracts separate from database models. Put analytics in testable service modules and parameterize queries.
- Add an Alembic migration for each schema change. Review the upgrade and downgrade, compare model metadata, and test upgrades against a dedicated PostgreSQL database.
- Use React, strict TypeScript, Tailwind, shadcn/ui and Recharts. Include keyboard operation, accessible labels, responsive layouts, and loading, empty, and error states.
- Use official packages and documentation. Keep dependency declarations and lockfiles synchronized. Do not change host security policy to make a dependency run.
- Keep secrets in environment variables, a Git-ignored local configuration, or a deployment secret store. Never log credentials or copy them into documentation or tests.
- Keep demo data deterministic and fictional. Do not add patient data or use the dashboard for clinical decisions. Document units, currency, period definitions, and assumptions for each metric.
- Run affected builds and tests before handoff. Record the evidence, issues, and remaining work in DEVELOPMENT_PROGRESS.md. Flag any scope or verification limits.
