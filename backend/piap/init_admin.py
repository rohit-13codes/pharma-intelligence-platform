"""Initialize the first PIAP administrator or reset an existing account password."""

import argparse
import getpass
import sys
import warnings
from uuid import uuid4

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select, text

from piap.auth_api import create_account, revoke_user_sessions
from piap.db import SessionLocal
from piap.security import HASHER
from piap.security_models import AuditEvent, User, UserRole
from piap.security_schemas import NEW_PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH, Password, Username


def hidden_input(prompt):
    # Windows getpass reads UTF-16 code units. Recombine pairs before validation.
    return getpass.getpass(prompt).encode("utf-16-le", errors="surrogatepass").decode("utf-16-le")


def read_password(parser):
    limits = f"{NEW_PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = hidden_input(f"New password ({limits}): ")
            confirmed = hidden_input("Confirm password: ")
    except getpass.GetPassWarning:
        parser.exit(1, "Password input could not be hidden. Use an interactive terminal.\n")
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "\nPassword entry canceled.\n")
    except UnicodeError:
        parser.exit(1, "Password contains incomplete Unicode input.\n")
    if password != confirmed:
        parser.exit(1, "Passwords differ.\n")
    try:
        return TypeAdapter(Password).validate_python(password).get_secret_value()
    except ValidationError as error:
        issue = error.errors(include_input=False, include_context=False)[0]
        if issue["type"] == "password_padding":
            parser.exit(1, f'{issue["msg"]}\n')
        parser.exit(1, f"Password must be {limits}.\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("--reset-password", action="store_true", help="Reset an existing PIAP account password")
    args = parser.parse_args()
    try:
        username = TypeAdapter(Username).validate_python(args.username).lower()
    except ValidationError:
        parser.exit(1, "Username must be 3-64 characters, start with a letter or digit, "
                    "and contain only ASCII letters, digits, periods, underscores, or hyphens.\n")
    if not sys.stdin.isatty():
        parser.exit(1, "Run this command in an interactive terminal.\n")
    password = read_password(parser)
    with SessionLocal.begin() as session:
        if args.reset_password:
            user = session.scalar(select(User).where(User.username == username).with_for_update())
            if user is None:
                parser.exit(1, "Account not found.\n")
            user.password_hash = HASHER.hash(password)
            revoke_user_sessions(session, user.id)
            action = "reset_password_cli"
        else:
            session.execute(text("SELECT pg_advisory_xact_lock(775051)"))
            if session.scalar(select(UserRole.user_id).where(UserRole.role == "administrator").limit(1)):
                parser.exit(1, "An administrator already exists. Use --reset-password for an existing account.\n")
            try:
                user = create_account(session, username, password, ["administrator"])
            except HTTPException as error:
                if error.status_code != 409:
                    raise
                parser.exit(1, "Account already exists.\n")
            action = "initialize_admin"
        session.add(AuditEvent(actor_id=None if args.reset_password else user.id, action=action, resource="user",
                               resource_id=str(user.id), correlation_id=uuid4(), outcome="success"))
    print("Password reset. Existing sessions revoked." if args.reset_password else "Administrator initialized.")


if __name__ == "__main__":
    main()
