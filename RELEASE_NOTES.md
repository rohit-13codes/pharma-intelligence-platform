# PIAP v1.0.0 candidate release

This review candidate packages the independently built, AI-assisted Pharma Intelligence & Analytics Platform. It uses fictional data to demonstrate batch inventory, sales, purchasing, financial analysis and demand planning.

## Included modules

- Commercial overview and retail analytics, catalog, suppliers, batch inventory, expiry, FEFO stock issue and receipt-layer costing.
- Invoices, partial returns and reversals, return quarantine, independent purchase review and partial receipt.
- Financial and supplier analytics, chronological forecasts, ABC/XYZ classification and inbound-aware recommendations.
- CSV/XLSX imports and CSV/XLSX/PDF exports.
- Registration, local verification and recovery, administrator approval, session security, six roles, audit events and the optional 0009 SMTP queue.
- Restricted PostgreSQL runtime, Caddy staging, health and monitoring, archive recovery, encrypted retention, CI and Docker preparation.

The release audit aligned inventory and catalog mutation controls with the existing backend permissions. Viewers can open records and inspect inventory without being presented with actions they cannot complete.

## Verification

| Check | Observed result |
| --- | --- |
| Backend | 42 restricted-runtime regression tests and one owner-only seed test passed. All 12 database privilege-denial probes passed. |
| Frontend | TypeScript/Vite and sandboxed Edge operations, intelligence, commerce, security and registration suites passed. The security suite now tests Viewer controls on catalog, inventory, batches and suppliers. |
| Active database | The active demo runs on 0008 under the current release decision. The fresh backup verified all 39 tables when restored in 3.50 seconds after a 2.70-second backup. |
| Clone migration | Upgrading the restored copy to 0009 preserved all 38 existing data-table fingerprints, including three account rows. The sole new table is the SMTP queue. Alembic found no metadata drift. |
| Reconciliation | The upgraded copy retained 1,000 medicines, 50 suppliers, 2,000 batches, 768 commercial rows and 100,001 retail records. Its all-time synthetic retail revenue was USD 11,335,862.72 across 449,488 booked units. 100,000 retail events lack complete cost attribution. |
| Forecasts | Existing forecast artifacts remain intact. Saved validation-selected portfolio models recorded held-out WAPE of 7.94%, 7.44% and 7.98% for 7, 30 and 90 days. The rolling 30-day selection reached 6.99% WAPE on its synthetic holdout. |
| Performance | The prior paced 25-client local run completed 7,205 requests with zero errors at 23.95 requests/s and 1.12 s P95. The encrypted 40-table drill restored in 5.48 seconds. |
| Screenshots and scans | Reviewed 21 genuine Edge screenshots. Dependency scans found no known vulnerabilities across 57 Python packages and the npm dependency tree. Gitleaks found no secrets in 167 publishable files. |
| Environment | Windows native verification continued. Docker runtime, hosted GitHub Actions, authorized real SMTP and external retention remain unverified. |

## Upgrade gate

Obtain explicit owner approval for an active demo upgrade. Verify any new writes since the rehearsal, then take a fresh backup if needed, confirm rollback via restoration to a separate database, and apply 0009 with the schema owner. Reapply the restricted runtime grants and verify readiness, login, registration, configured mail mode, business workflows, model artifact hashes, row counts and reconciliation. Treat a destructive Alembic downgrade as a separate operation requiring its own authorization.

## Candidate publication

The recommended repository name is `pharma-intelligence-platform`. The workspace has no configured remote or existing commit history. Review the [publication checklist and exact commands](CONTRIBUTING.md), [limitations](KNOWN_LIMITATIONS.md), [architecture](ARCHITECTURE.md), and [operations runbook](OPERATIONS_RUNBOOK.md) before authorizing the first push or a GitHub release. A project license and publication decision are still pending.

[Portfolio resume bullets](CAREER_PORTFOLIO.md) · [Interview guide](INTERVIEW_GUIDE.md) · [Demo storyboard](DEMO_SCRIPT.md) · [Screenshot gallery](documentation/SCREENSHOTS.md) · [v2.0 roadmap](PROJECT_SUMMARY.md#v20-roadmap)
