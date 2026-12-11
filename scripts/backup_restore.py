"""Restore and verify a PIAP archive, optionally taking a fresh backup first."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

import psycopg
from psycopg import sql

from piap.db import engine


def arguments(database):
    url = engine.url
    return dict(url.query, host=url.host, port=url.port, user=url.username,
                password=url.password, dbname=database)


def pg_command(database, *command):
    # libpq reads the connection settings from the environment, never argv.
    env = os.environ.copy()
    for name, value in arguments(database).items():
        if value is not None:
            env["PG" + {"dbname": "database"}.get(name, name).upper()] = str(value)
    subprocess.run(command, env=env, check=True)


def fingerprints(connection, tables=None):
    connection.execute("SET LOCAL TIME ZONE 'UTC'")
    if tables is None:
        tables = [name for (name,) in connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")]
    result = {}
    for name in tables:
        checksum = hashlib.sha256()
        query = sql.SQL(
            "COPY (SELECT to_jsonb(t)::text FROM public.{} AS t ORDER BY (to_jsonb(t)::text) COLLATE \"C\") TO STDOUT"
        ).format(sql.Identifier(name))
        with connection.cursor().copy(query) as stream:
            for block in stream:
                checksum.update(block)
        count = connection.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name))).fetchone()[0]
        result[name] = {"rows": count, "sha256": checksum.hexdigest()}
    return result


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup(archive, source):
    archive.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with psycopg.connect(**arguments(source)) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = connection.execute("SELECT pg_export_snapshot()").fetchone()[0]
        pg_command(source, "pg_dump", "-w", "--format=custom", "--no-owner", "--no-acl",
                   f"--snapshot={snapshot}", f"--file={archive}")
        return {
            "database": source,
            "revision": connection.execute("SELECT version_num FROM alembic_version").fetchone()[0],
            "archive_sha256": sha256(archive),
            "archive_bytes": archive.stat().st_size,
            "tables": fingerprints(connection),
        }


def restore(archive, target, expected):
    with psycopg.connect(**arguments("postgres"), autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
    pg_command(target, "pg_restore", "-w", "--dbname", target, "--single-transaction", "--exit-on-error",
               "--no-owner", "--no-acl", str(archive))
    with psycopg.connect(**arguments(target)) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        actual = fingerprints(connection)
        trigger = connection.execute(
            "SELECT tgenabled FROM pg_trigger WHERE tgrelid='public.audit_events'::regclass "
            "AND tgname='audit_append_only'").fetchone()
    if expected != actual or trigger not in (("O",), ("A",)):
        raise SystemExit("Restore verification failed: table fingerprints or audit trigger differ.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--restore-db")
    parser.add_argument("--backup-only", action="store_true", help="Create an archive and manifest without a restore database")
    parser.add_argument("--from-archive", action="store_true", help="Use an existing archive and its manifest")
    options = parser.parse_args()
    target = options.restore_db
    archive = options.archive.resolve()
    manifest = archive.with_suffix(".json")
    if options.backup_only and (options.from_archive or target):
        parser.error("--backup-only cannot be combined with a restore.")
    if not options.backup_only and (not target or
                                    not re.fullmatch(r"piap_restore_[a-z0-9_]{1,40}", target)
                                    or target == engine.url.database):
        parser.error("Use a new database named piap_restore_<identifier>.")
    if archive.suffix != ".dump":
        parser.error("Use a .dump archive.")
    started = time.monotonic()
    if options.from_archive:
        if not os.environ.get("DATABASE_URL"):
            parser.error("Set DATABASE_URL explicitly to the destination server owner.")
        if not archive.is_file() or not manifest.is_file():
            parser.error("Supply a previously verified archive and its adjacent .json manifest.")
        evidence = json.loads(manifest.read_text(encoding="utf-8"))
        if sha256(archive) != evidence["archive_sha256"]:
            raise SystemExit("Archive SHA-256 differs from the manifest.")
    else:
        if archive.exists() or manifest.exists():
            parser.error("Use a new .dump archive path.")
        evidence = backup(archive, engine.url.database)
        if options.backup_only:
            evidence["backup_seconds"] = round(time.monotonic() - started, 2)
            manifest.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
            print(f"Archived {len(evidence['tables'])} tables at {evidence['revision']}.")
            return
    restore_started = time.monotonic()
    restore(archive, target, evidence["tables"])
    restore_elapsed = time.monotonic() - restore_started
    if not options.from_archive:
        manifest.write_text(json.dumps({
            **evidence,
            "restored_database": target,
            "backup_seconds": round(restore_started - started, 2),
            "restore_and_verify_seconds": round(restore_elapsed, 2),
        }, indent=2), encoding="utf-8")
        print(f"Archive: {evidence['archive_bytes']:,} bytes; backup {restore_started-started:.2f}s.")
    print(f"Verified {len(evidence['tables'])} tables and the audit trigger in {target} "
          f"at {evidence['revision']} in {restore_elapsed:.2f}s.")


if __name__ == "__main__":
    main()
