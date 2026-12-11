# Disaster recovery

Store database archives, signed audit checkpoints, the forecasting ZIP and the demand JSON off-host under an approved retention policy. Model files are separate from PostgreSQL. The local staging storage test used a directory on the same device. A local copy alone offers no recovery after total device loss.

## Create and encrypt a recoverable archive

Use an owner or dedicated backup login with the required read permissions. In an approved private directory, create a signed audit checkpoint and then take the database backup. Quiesce writes for a drill where the checkpoint must correspond to the backup. Keep the HMAC signing key and the age recovery identity outside the database, backup files and uploader identity.

```powershell
python scripts/audit_checkpoint.py create .local/recovery/audit.json
python scripts/backup_restore.py .local/recovery/demo.dump --backup-only
python scripts/retain_backup.py publish .local/recovery/demo.dump .local/encrypted-store --recipients .local/age-recipients --audit .local/recovery/audit.json --status-file .local/recovery/backup-status.json
python scripts/retain_backup.py retention-plan .local/encrypted-store --keep 14
```

The mounted-directory adapter requires an existing private destination. The command emits an encrypted-object SHA-256 and returns a failure status on error. Monitor both the scheduler exit code and the timestamp in the status file. The retention-plan command lists candidates for operator-managed removal. For approved S3 retention, copy only encrypted bundles and require bucket versioning, blocked public access, encrypted storage, TLS, and a lifecycle policy. Separate the prefix-scoped publisher from the recovery reader and lifecycle administrator. External upload remains an operator action.

## Recover to a replacement instance

Supply the encrypted bundle and its independently retained SHA-256. Use the protected age identity to decrypt to a new private working directory, then run archive-only PostgreSQL recovery against an isolated replacement instance.

```powershell
python scripts/retain_backup.py receive <bundle.tar.age> .local/recovered --identity <private-identity> --sha256 <retained-hex-digest>
python scripts/backup_restore.py .local/recovered/database.dump --from-archive --restore-db piap_restore_replacement
```

Set `DATABASE_URL` explicitly to the replacement database owner's connection before restoring. The manifest comparison includes table fingerprints and checks the audit trigger. Reapply runtime privileges, check Alembic metadata, attach the retained model artifacts, and verify the signed audit checkpoint with its retained key. The checkpoint embeds the source database name. For a replacement with a new name, compare on a separate instance at the original logical name or preserve a recovery record documenting the verified archive and checkpoint equivalence. A later checkpoint may contain data absent from an earlier archive.

Run a restricted-role API smoke test before promotion. Rotate signing secrets and revoke recovered authentication sessions before exposing the replacement instance. Record recovery point, elapsed restore time, the archive object version and validation results. The local measurements cover a small synthetic database and exclude download, approval and promotion.
