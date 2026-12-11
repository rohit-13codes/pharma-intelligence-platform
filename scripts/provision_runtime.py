"""Provision an unprivileged application login and write its URL to a private file."""
import argparse
from pathlib import Path
import re
from secrets import token_urlsafe

import psycopg
from psycopg import sql

from backup_restore import arguments
from piap.db import ROOT, engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("login")
    parser.add_argument("url_file", type=Path)
    parser.add_argument("--refresh", action="store_true", help="Reapply grants for an existing runtime login")
    options = parser.parse_args()
    if not re.fullmatch(r"piap_app_[a-z0-9_]{1,32}", options.login):
        parser.error("Use a new role named piap_app_<identifier>.")
    destination = options.url_file.resolve()
    if not destination.is_relative_to(ROOT / ".local") or destination.exists() != options.refresh:
        parser.error("Use an ignored .local file. It must exist only when refreshing.")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    role = sql.Identifier(options.login)
    password = token_urlsafe(48)
    group_name = options.login.replace("piap_app_", "piap_runtime_", 1)
    group = sql.Identifier(group_name)
    grants = (ROOT / "deployment" / "runtime-grants.sql").read_text(encoding="ascii").replace("piap_runtime", group_name)
    with psycopg.connect(**arguments(engine.url.database), autocommit=True) as connection:
        connection.execute(grants)
        if options.refresh:
            connection.execute(sql.SQL("GRANT {} TO {}").format(group, role))
            print("Restricted grants reapplied.")
            return
        with connection.transaction():
            # PostgreSQL does not accept bind parameters in CREATE ROLE.
            connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} "
                                      "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
                               .format(role, sql.Literal(connection.pgconn.encrypt_password(
                                   password.encode(), options.login.encode(), b"scram-sha-256").decode())))
            connection.execute(sql.SQL("GRANT {} TO {}").format(group, role))
            connection.execute(sql.SQL("ALTER ROLE {} IN DATABASE {} SET statement_timeout = '15s'")
                               .format(role, sql.Identifier(engine.url.database)))
            connection.execute(sql.SQL("ALTER ROLE {} IN DATABASE {} SET lock_timeout = '5s'")
                               .format(role, sql.Identifier(engine.url.database)))
            url = engine.url.set(username=options.login, password=password).render_as_string(hide_password=False)
            # If the file write fails, roll back role creation.
            with open(destination, "x", encoding="utf-8", opener=private_file) as stream:
                stream.write(url + "\n")
    print("Restricted login provisioned. Its URL is in the ignored file.")


def private_file(path, flags):
    import os
    return os.open(path, flags, 0o600)


if __name__ == "__main__":
    main()
