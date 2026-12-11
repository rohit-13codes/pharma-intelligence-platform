# PIAP threat model

## Assets and trust boundaries

PIAP stores identities, password hashes, session records, synthetic retail and procurement records, inventory layers, approvals, financial summaries and audit events. The browser reaches the FastAPI service through a loopback Vite proxy during development. FastAPI reaches PostgreSQL with configured credentials. The API consumes spreadsheet uploads and local forecast artifacts, and returns reports to authorized callers.

## Threats and controls

| Threat | Control and residual exposure |
| --- | --- |
| Credential guessing or enumeration | Argon2id, a dummy hash for unknown usernames, generic sign-in errors and PostgreSQL failed-attempt buckets. The fixed window can temporarily block legitimate users, and the peer bucket aggregates callers behind one proxy. |
| Token theft or replay | Short-lived signed access tokens, HttpOnly cookies, database revocation and single-use refresh rotation with family revocation on reuse. TLS and trusted proxy configuration are required off loopback. A compromised host or active XSS can act through the user’s browser. |
| Cross-origin requests | Explicit credentialed CORS origins, strict SameSite cookies and Origin validation on cookie mutations. The production frontend preview sets a restrictive CSP. |
| Unauthorized actions or ID changes | Deny-by-default backend route policy, permissions checked against the live session, endpoint-specific transition checks and independent purchase review. PIAP uses a single organization-wide data boundary. |
| SQL injection or mass assignment | Bound SQLAlchemy parameters, enumerated operations and strict input schemas. Alembic DDL is shipped as reviewed, versioned code. |
| Malicious uploads or exports | Raw body, file, workbook and row limits, rejected formula cells, escaped CSV text and literal XLSX text. Upload handling is synchronous with the committing transaction and does not include malware scanning. |
| Audit removal or disclosure | Administrator-only readers, vocabulary-based audit fields, no raw request bodies, and an append-only database trigger. A privileged database operator can alter storage. Backup and external retention are deployment controls. |
| Stock overselling or invalid release | Serialized medicine writes, FEFO lot ordering, cost-layer quantity constraints and quarantine inspection under transaction locks. Invalid expiry, condition and repeated dispositions are rejected. |
| Incorrect valuations | Receipt-specific cost layers for new receipts, conservative opening-balance reconciliation and explicit unknown cost propagation. Historical evidence gaps remain visible. |

Application users and database administrators are distinct trust levels. Operational monitoring, recovery exercises, external audit retention, dependency scanning and quality-system validation remain necessary before extending the deployment boundary.

## Release review additions

The publication boundary includes screenshots, authored instructions and future Git history. Use an isolated synthetic database for captured interfaces, mask sensitive audit identifiers, and review staged files and secret-scan results before any approved push. Backup archives and SMTP delivery require independent authorization and private destinations. The native demo verification does not establish the security of a public deployment.
