"""Sign and verify a point-in-time prefix of the append-only audit log."""
import argparse
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path

import psycopg

from backup_restore import arguments
from piap.db import engine


def fingerprint(upto=None):
    checksum = sha256()
    with psycopg.connect(**arguments(engine.url.database)) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        if upto is None:
            # Wait for in-flight inserts so a late commit cannot fill an earlier ID.
            connection.execute("SET LOCAL lock_timeout = '5s'")
            connection.execute("LOCK TABLE public.audit_events IN SHARE MODE")
        connection.execute("SET LOCAL TIME ZONE 'UTC'")
        if upto is None:
            upto, = connection.execute("SELECT coalesce(max(id), 0) FROM public.audit_events").fetchone()
        rows, = connection.execute("SELECT count(*) FROM public.audit_events WHERE id <= %s", (upto,)).fetchone()
        with connection.cursor().copy(
            "COPY (SELECT to_jsonb(a)::text FROM public.audit_events a WHERE id <= %s ORDER BY id) TO STDOUT",
            (upto,),
        ) as stream:
            for chunk in stream:
                checksum.update(chunk)
    return {"version": 1, "database": engine.url.database, "last_id": upto,
            "rows": rows, "digest": checksum.hexdigest()}


def sign(document, key):
    payload = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(key, payload, sha256).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "verify"))
    parser.add_argument("file", type=Path)
    options = parser.parse_args()
    key = os.environ.get("PIAP_AUDIT_CHECKPOINT_KEY", "").encode()
    if len(key) < 32:
        parser.error("Supply an independent checkpoint key of at least 32 bytes.")
    if options.action == "create":
        document = fingerprint()
        with options.file.open("x", encoding="utf-8") as stream:
            json.dump({"checkpoint": document, "signature": sign(document, key)}, stream, indent=2)
    else:
        with options.file.open(encoding="utf-8") as stream:
            saved = json.load(stream)
        document = saved["checkpoint"]
        if not hmac.compare_digest(sign(document, key), saved["signature"]):
            raise SystemExit("Audit checkpoint signature mismatch.")
        if document != fingerprint(document["last_id"]):
            raise SystemExit("Audit log prefix differs from the signed checkpoint.")
    print(f"Audit checkpoint {options.action}: {document['rows']} rows through ID {document['last_id']}.")


if __name__ == "__main__":
    main()
