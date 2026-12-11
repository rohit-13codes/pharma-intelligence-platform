# PIAP staging and recovery

The staging recipe serves the production frontend and API through Caddy on loopback HTTPS. A PostgreSQL owner handles migrations, the recovery drill and audit checkpoints. The web process uses a separate database login. Docker staging provisions PostgreSQL 17 on an internal network and mounts the existing forecast artifacts read-only. The active native demo uses its existing PostgreSQL instance.

## Database setup

- Point `DATABASE_URL` to the migration owner using a secret store or an ignored local configuration. Run `python -m alembic -c backend/alembic.ini upgrade head` and `python -m alembic -c backend/alembic.ini check` with `PYTHONPATH=backend`. Seed only a new, dedicated demo database.
- With the owner connection, run `python scripts/provision_runtime.py piap_app_staging .local/staging-runtime-url`. Choose a deployment-specific login suffix. The script applies `runtime-grants.sql` to a deployment-specific group and creates a SCRAM login. Preserve access to the separate owner for migrations and restore. Run the same provisioning command with `--refresh` after migrations to reapply the checked-in grants to an existing login.
- Supply the resulting URL to the API as its `DATABASE_URL`. Run `python scripts/verify_runtime.py` from an isolated test environment with that URL. The probe opens an actual runtime connection, checks 12 denials and rolls back its synthetic audit insert. PostgreSQL sequences may advance when an insert rolls back.
- The runtime can mutate application tables required by current features. It can read and append audit rows, with IDs and timestamps assigned by PostgreSQL. Table ownership, migrations, protected commercial source data and audit alteration stay with the owner. The runtime has a 15-second statement timeout and a 5-second lock timeout. Use separate PostgreSQL instances or per-database connection rules where network isolation is required. [PostgreSQL GRANT](https://www.postgresql.org/docs/17/sql-grant.html)

## Recovery drill and audit retention

Run the owner-side commands below from the repository root. PostgreSQL client tools of the same major version must be available on PATH. Choose a fresh archive path and a fresh database name on each run.

```powershell
$env:PYTHONPATH = 'backend'
python scripts/backup_restore.py .local/recovery/demo.dump --restore-db piap_restore_new
python scripts/audit_checkpoint.py create .local/recovery/audit.json
python scripts/audit_checkpoint.py verify .local/recovery/audit.json
```

Use `backend;.local/python` for the existing Windows SQLAlchemy source-build workaround. The backup utility uses a single exported PostgreSQL snapshot, restores to an empty database in one transaction and compares all public table row counts and SHA-256 fingerprints. It also checks that the audit trigger is enabled. The manifest records the database revision, file digest and timings. The script keeps the restore database for inspection. Recovery into a replacement environment requires recreating deployment logins and grants and providing the separate forecast ZIP and demand JSON. Database archives include authentication data. Keep archives, credentials and recovery manifests private and retain a protected off-host copy. [PostgreSQL pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html)

Provide `PIAP_AUDIT_CHECKPOINT_KEY` through a protected secret store separate from the database and API. Checkpoint creation briefly takes a SHARE lock so in-flight inserts complete before the audit prefix is sealed. Verification accepts subsequent append-only growth and compares the sealed prefix by ID. Retain checkpoints externally with immutable storage and independent key access. The database owner can still change the database, and a compromised runtime can append misleading entries. The checkpoints help detect changes to previously sealed rows when the retained key and checkpoint are protected.

### Restore a retained backup to a replacement instance

Set `DATABASE_URL` explicitly to the replacement PostgreSQL server's owner connection. Use a trusted copy of the archive and its adjacent JSON manifest. The restore-only command checks the archive SHA-256 before creating a fresh database, restores in one transaction, and verifies all table fingerprints and the audit trigger. It uses only the destination connection and refuses an existing destination database.

```powershell
python scripts/backup_restore.py .local/recovery/demo.dump --from-archive --restore-db piap_restore_replacement
```

Provision a fresh runtime login on the recovered database, verify the grants, and mount the retained forecast artifacts. Before serving recovered authentication traffic, rotate the application signing key and revoke recovered sessions using the authorized owner procedure. Keep the restore isolated until those checks are complete.

## Loopback HTTPS

Use the [operations runbook](../OPERATIONS_RUNBOOK.md) to generate Docker secrets, set the models directory, and start or stop staging safely. PostgreSQL initializes persistent named storage on first start. The migration service consumes only the owner credential. FastAPI consumes only the runtime credential and signing key. The optional SMTP worker uses its dedicated SMTP and mail-token secrets.

The proxy uses a local CA. Export only its public root certificate for intended clients and supply it explicitly during verification. The API and PostgreSQL have no published port in staging. Liveness is at `/api/live`, readiness at `/api/health`, and administrator operations metrics at `/api/operations/status`. [Caddy TLS configuration](https://caddyserver.com/docs/caddyfile/directives/tls) · [Docker Compose health checks](https://docs.docker.com/compose/how-tos/startup-order/)

For a native loopback rehearsal, run the API with `AUTH_ORIGINS=https://localhost:8443`, `AUTH_SECURE_COOKIES=true`, and `AUTH_LOCAL_EMAIL=false`. Serve `frontend/dist` using the checked-in Caddyfile. Set `PIAP_WEB_ROOT` to the build directory, `PIAP_CADDY_DATA` to a private working directory and `PIAP_API_UPSTREAM` to the API listener. Caddy defaults to binding IPv4 loopback with this file. The following verification commands accept the exported local CA and a generated administrator fixture stored privately.

```powershell
python scripts/verify_staging.py <root-ca.crt> <fixture.json>
python scripts/load_local.py https://localhost:8443 <fixture.json> --ca <root-ca.crt> --concurrency 8 --rounds 8
```

The GitHub Actions workflow provisions an ephemeral PostgreSQL service and runs migrations, recovery checks, runtime security tests and the production build. A manual run can additionally produce a downloadable Docker image archive. Review and deploy to an authorized environment separately. [GitHub PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)
