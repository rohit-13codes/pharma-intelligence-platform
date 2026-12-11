# PIAP security

Run PIAP as a loopback-only synthetic demo. Report suspected security defects privately to the repository owner through an agreed channel. Include the affected version, observable impact and sanitized logs. Keep passwords, connection strings and session cookies out of reports and screenshots.

## Authentication and operations

- Run the Alembic upgrade with a schema owner, then initialize the first administrator using the interactive `piap.init_admin` command. Set a randomly generated `AUTH_SIGNING_KEY` of at least 32 bytes through ignored local configuration or a secret store. The application declines to issue or verify sessions without a suitable key.
- Passwords use Argon2id. HS256 access tokens expire after five minutes and reference a live PostgreSQL session. Refresh secrets have 384 bits of randomness before encoding. The server stores SHA-256 digests, marks each token used when rotating, and revokes the session family if an old refresh token is presented. Session lifetime is eight hours from sign-in.
- Session cookies are HttpOnly, SameSite Strict, and scoped to API paths. Set `AUTH_SECURE_COOKIES=true` behind HTTPS. Configure `AUTH_ORIGINS` as an explicit comma-separated list. Cookie-authenticated mutations and authentication endpoints require an allowed Origin. For local development, launch Uvicorn with `--no-proxy-headers`; for deployment, explicitly trust only the actual reverse proxy.
- PostgreSQL limits failed sign-ins by username and peer over a 15-minute window. The API uses a generic message for bad credentials and disabled users. Password changes and administrator account access changes revoke all sessions for the affected user. Roles and permissions are checked against the database on each API request.
- Restrict the runtime database role to the business grants it needs. Keep it separate from the schema owner and deny `UPDATE`, `DELETE`, `TRUNCATE`, `ALTER`, and ownership of audit storage. The application needs `SELECT`, `INSERT`, and usage of the audit identity sequence. The append-only trigger protects ordinary SQL writes. The schema owner and superusers can still alter these controls.
- Preserve audit events and the corresponding business tables in backups. Failed or denied requests recorded after the response handler depend on PostgreSQL availability. Sensitive operation audits are written in their business transaction where described in the architecture.

## Deployment and verification limits

Before shared deployment, validate TLS, secret rotation, backup recovery, database privilege separation, audit retention, monitoring and an identity recovery process. MFA, external immutable audit storage, tenant isolation and distributed request throttling beyond the PostgreSQL sign-in limits are outside this milestone. A browser or host compromise can impair a signed-in user’s session. Keep dependency pins and security advisories under review.

Return quarantine is a demo control. Real pharmaceutical returns require validated inspection, chain of custody, quality release authority, disposal procedures and regulatory review. Keep data fictional and keep the service off public networks during development.

## Self-service accounts

Registration, email verification, recovery, and sign-in use the existing origin controls and PostgreSQL rate counters. Registration creates an inactive account with no role. Verification requires both the link and the account password. A verified account stays inactive until an administrator approves it. Approval adds only Viewer, and administrator role management controls further grants. Rejected accounts stay inactive. Review decisions and lifecycle events are audited without passwords, raw tokens, or email addresses.

Verification and reset tokens have independent purposes, expiration times, and SHA-256 digests. Token consumption and the user update run together under an account lock. A password reset revokes that account's server-side sessions. Link requests return the same response for known and unknown email addresses.

The opt-in local outbox writes raw links only to ignored workspace files. Keep access to `.local/auth-mail` restricted to local developers, and clear used or expired messages. The API serves no mailbox endpoint. Production email delivery requires a separate integration. Keep `AUTH_LOCAL_EMAIL` disabled in shared deployments.

## Staging and audit retention

The runtime account is separate from the owner. PostgreSQL enforces append-only audit storage with column-scoped inserts and an always-enabled trigger. Owner-side HMAC checkpoints seal already committed audit rows, with their keys and retention outside the runtime. See the [recovery and staging runbook](deployment/README.md) for the commands, credential boundaries, and local CA workflow.

## Day 7 deployment security

Staging and cloud validate their HTTPS origins, cookie configuration, trusted hosts and secret settings at process startup. Readiness also checks actual PostgreSQL runtime privileges. Docker staging uses private networking, non-root application containers and file-based credentials. Cloud ingress is a separate configuration for an authorized deployment.

SMTP requires certificate-validated TLS except for controlled loopback development. The queue retains recipient and retry metadata and derives account-link tokens with a separate key. SMTP failures log only a queue identifier, failure class and attempt count. Backups use age recipient encryption with separate recovery identities and checksum validation. For configuration, limitations and procedures, see the [operations runbook](OPERATIONS_RUNBOOK.md) and [disaster recovery guide](DISASTER_RECOVERY.md).

## Candidate release and disclosure

The release was reviewed using restricted database credentials, local security scans and authorization regressions. Report a suspected issue privately through an agreed owner channel. Screenshots use isolated synthetic identities and redact audit identifiers. Keep operational archives and mail outboxes private. See [release evidence](RELEASE_NOTES.md) for deployment gates.
