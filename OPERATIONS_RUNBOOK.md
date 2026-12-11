# PIAP operations runbook

## Operate the local demo

The Windows demo uses Python 3.13, the existing PostgreSQL 17 cluster and a Vite loopback frontend. Keep the owner connection for migrations and use the restricted runtime URL for Uvicorn. Keep the existing model ZIP and demand JSON private and mount or configure them read-only. The settings template is `.env.example`. Follow the existing README for starting the API and frontend in separate terminals. Stop only the corresponding terminals or use the dedicated Compose command for containers.

## Start and stop Docker staging

Docker Desktop for Windows with Linux containers requires a supported 64-bit Windows release, WSL 2.1.5 or later, SLAT, enabled hardware virtualization and at least 8 GB RAM. Docker Compose 2.24.4 or later is required for the cloud override syntax. On this 12 GB laptop, allow about 4 GiB for the Linux Docker VM and keep at least 10 GiB disk headroom for images and build layers. WSL and Windows features require the operator's approval to enable or install. [Windows prerequisites](https://docs.docker.com/desktop/setup/install/windows-install/) · [WSL guidance](https://docs.docker.com/desktop/features/wsl/best-practices/)

1. Run `python scripts/staging.py secrets` from the repository root to generate new ignored staging secrets. Keep the secret directory private. On Linux, the directory can be mode 0700 with individual Compose-mounted files readable by the mapped non-root UID. The Linux runner uses mode 0444 inside the 0700 directory.
2. Copy `deployment/staging.env.example` to `.local/staging.env`. Use absolute paths for `PIAP_SECRETS_DIR` and the directory containing `day3-forecasts.zip` and `day4-demand.json`.
3. Run `python scripts/staging.py check` and then `python scripts/staging.py start`. Compose provisions the PostgreSQL roles on a fresh volume, applies Alembic as the database owner, and waits for the runtime API to be ready. The normal path never reinitializes an existing volume.
4. Export the public Caddy CA with `docker compose --env-file .local/staging.env -f deployment/compose.yaml cp web:/data/caddy/pki/authorities/local/root.crt .local/staging-ca.crt`. Verify via `python scripts/staging.py health --ca .local/staging-ca.crt`. The only published staging listener is loopback HTTPS at port 8443.
5. An approved operator can create the first administrator using `docker compose --env-file .local/staging.env -f deployment/compose.yaml exec api python -m piap.init_admin admin`. See the CLI help, and enter the password at its private prompt.
6. Run `python scripts/staging.py stop` to stop this Compose project. Volumes persist. For existing volumes, rotate credentials in PostgreSQL and the secret store together. The initialization script executes only on an empty database volume.

The cloud overlay uses `deployment/compose.cloud.yaml` and a real hostname only in an approved deployment. It enables public-facing ports and is outside the local launch script. See [cloud design and estimates](CLOUD_ARCHITECTURE.md).

## Monitor and respond

- Use `/api/live` for process liveness and `/api/health` for database readiness. In staging or cloud, readiness checks that the database login lacks owner-level and audit rewrite privileges. With SMTP enabled it also checks the queue schema.
- An administrator can query `/api/operations/status`. The response reports CPU seconds, resident memory, checked-out pool connections, request counts, 5xx rate, cumulative latency buckets, forecast availability and backup-status markers. Counters are per process and restart with it. `PIAP_REQUEST_LOGS=true` logs request templates, status, correlation ID and latency. Credentials, tokens and email bodies stay outside the log payload.
- Treat an absent backup success marker, elevated database pool usage, sustained latency or a rising 5xx count as an operator signal. Export logs to CloudWatch and alert from a separately approved deployment. Set `PIAP_BACKUP_STATUS` to the scheduler's private status file if the API needs to report it.
- SMTP is opt-in through `deployment/compose.smtp.yaml`. Set the canonical HTTPS link origin and provider settings from `deployment/smtp.env.example`. Mount `smtp_password` and `mail_token_key`. The worker retries transient failures with backoff and stops after five failed attempts or expiry. SMTP delivery is at least once, so a provider acknowledgment or network failure may cause duplicate mail. A token still has a single successful use. Empty SMTP credentials are allowed only for providers that support operating without them, such as a controlled local receiver. Plain SMTP is restricted to loopback development.
- A signed audit checkpoint detects changes to the covered prefix. Collect structured logs and sealed checkpoints off-host only through approved storage and separately protected keys.

Use the [disaster recovery procedure](DISASTER_RECOVERY.md) and [verification evidence](DEVELOPMENT_PROGRESS.md) for drills and handoff.



For optional database reporting, provision a dedicated NOLOGIN `piap_reporting` group and apply `deployment/reporting-grants.sql` with the owner. A DBA can assign the group to a separate read-only reporting login. It covers the commercial monthly aggregates and their dimensions. Application users continue to receive reports based on their PIAP roles.

The native reverse proxy test uses peer-based throttling with untrusted forwarded headers disabled. Clients behind the same proxy can share the peer rate budget. Before shared deployment, test an explicit trusted-proxy allowlist for forwarded client identity and confirm the effective limits.

## Restart this Windows demo

The current native demo uses the existing PostgreSQL cluster on 127.0.0.1:55432. Use the existing restricted database URL, signing key, and forecast artifacts from `.local`. If needed, start only the workspace PostgreSQL cluster using its own data directory and loopback port.

```powershell
pg_ctl -D .local/pg17 -l .local/pg17.log -o "-h 127.0.0.1 -p 55432" -w start
```

In the API terminal, use the workspace's approved SQLAlchemy compatibility path if native import is blocked by Windows Application Control.

```powershell
$env:PYTHONPATH = 'backend;.local/python'
$env:DATABASE_URL = (Get-Content .local/day6-runtime-url -Raw).Trim()
$env:AUTH_SIGNING_KEY = (Get-Content .local/auth-signing-key -Raw).Trim()
$env:FORECAST_ARTIFACT = (Resolve-Path .local/day3-forecasts.zip).Path
$env:DEMAND_ARTIFACT = (Resolve-Path .local/day4-demand.json).Path
$env:AUTH_LOCAL_EMAIL = 'true'
$env:AUTH_EMAIL_APP_URL = 'http://127.0.0.1:5173'
$env:AUTH_ORIGINS = 'http://127.0.0.1:5173,http://127.0.0.1:8000'
.\.venv\Scripts\python.exe -m uvicorn piap.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In a second terminal use `npm.cmd --prefix frontend run dev`. A previously built frontend can use `npm.cmd --prefix frontend run preview -- --port 5173 --strictPort`. The commands are intended for stopped demo processes. The migration decision is separate.

If the SQLAlchemy native wheel is blocked, use its official pure-Python source build in the ignored workspace. This does not require changing Windows policies.

```powershell
$env:DISABLE_SQLALCHEMY_CEXT = '1'
.\.venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple --target .local/python --no-deps --no-binary SQLAlchemy SQLAlchemy==2.1.10
```
