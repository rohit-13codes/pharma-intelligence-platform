"""Check effective database grants through the real application login."""
from uuid import uuid4

import psycopg

from backup_restore import arguments
from piap.db import engine


def main():
    with psycopg.connect(**arguments(engine.url.database), autocommit=True) as connection:
        flags = connection.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, "
            "pg_has_role(current_user, %s, 'USAGE') FROM pg_roles WHERE rolname=current_user",
            (engine.url.username.replace("piap_app_", "piap_runtime_", 1),),
        ).fetchone()
        assert flags == (False, False, False, False, False, True)
        assert connection.execute("SELECT count(*) FROM monthly_sales").fetchone()[0] > 0
        for statement in (
            "UPDATE audit_events SET action = action WHERE false",
            "DELETE FROM audit_events WHERE false",
            "TRUNCATE audit_events",
            "ALTER TABLE audit_events DISABLE TRIGGER audit_append_only",
            "ALTER TABLE auth_users ADD COLUMN forbidden_probe integer",
            "CREATE TABLE public.forbidden_probe (id integer)",
            "UPDATE monthly_sales SET units = units WHERE false",
            "DELETE FROM sale_records WHERE false",
            "SELECT * FROM alembic_version",
            "SET session_replication_role = replica",
            "SELECT setval('audit_events_id_seq', 1)",
            "INSERT INTO audit_events(id) VALUES (0)",
        ):
            try:
                with connection.transaction(force_rollback=True):
                    connection.execute(statement)
            except psycopg.errors.InsufficientPrivilege:
                continue
            raise AssertionError(f"Restricted runtime accepted: {statement}")
        with connection.transaction(force_rollback=True):
            event, = connection.execute(
                "INSERT INTO audit_events(correlation_id, action, resource, outcome) "
                "VALUES (%s, 'grant_probe', 'verification', 'success') RETURNING id", (uuid4(),)
            ).fetchone()
            assert connection.execute("SELECT action FROM audit_events WHERE id = %s", (event,)).fetchone() == ("grant_probe",)
    print("Runtime SELECT and audit INSERT succeeded; all 12 forbidden operations were denied.")


if __name__ == "__main__":
    main()
