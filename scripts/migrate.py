"""Apply schema changes and refresh deployment-specific runtime privileges."""
import os
from pathlib import Path
import re

from alembic import command
from alembic.config import Config
import psycopg

from backup_restore import arguments
from piap.db import engine


def main():
    group = os.environ.get("PIAP_RUNTIME_GROUP", "piap_runtime_staging")
    if not re.fullmatch(r"piap_runtime_[a-z0-9_]{1,32}", group):
        raise SystemExit("Invalid runtime group name")
    root = Path(__file__).resolve().parents[1]
    grant_file = root / "deployment" / "runtime-grants.sql"
    with psycopg.connect(**arguments(engine.url.database), autocommit=True) as connection:
        exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (group,)).fetchone()
        if not exists:
            raise SystemExit("Provision the runtime group before applying migrations.")
        connection.execute("SELECT pg_advisory_lock(71798612)")
        command.upgrade(Config(str(root / "backend" / "alembic.ini")), "head")
        connection.execute(grant_file.read_text(encoding="ascii").replace("piap_runtime", group))


if __name__ == "__main__":
    main()
