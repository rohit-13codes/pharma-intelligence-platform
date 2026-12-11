import argparse
import json
import os
from pathlib import Path
from secrets import token_urlsafe
from uuid import UUID, uuid4

from dotenv import dotenv_values
from sqlalchemy import update
from sqlalchemy.engine import make_url

from piap.auth_api import create_account, revoke_user_sessions
from piap.db import ROOT, SessionLocal
from piap.security_models import User


def main():
    parser = argparse.ArgumentParser(description="Manage temporary accounts for local browser verification")
    parser.add_argument("file", type=Path)
    parser.add_argument("--disable", action="store_true")
    args = parser.parse_args()
    target = os.environ.get("DATABASE_URL")
    demo = dotenv_values(ROOT / ".env").get("DATABASE_URL")
    if not target or (demo and make_url(target).database == make_url(demo).database
                      and make_url(target).port == make_url(demo).port):
        parser.exit(1, "Set DATABASE_URL to the dedicated verification database.\n")
    target_file = args.file.resolve()
    if not target_file.is_relative_to(ROOT / ".local"):
        parser.exit(1, "Keep verification account files under the ignored .local directory.\n")
    with SessionLocal.begin() as session:
        if args.disable:
            for value in json.loads(target_file.read_text(encoding="utf-8")).values():
                user_id = UUID(value["id"])
                revoke_user_sessions(session, user_id)
                session.execute(update(User).where(User.id == user_id).values(active=False))
            return
        entries = {}
        for role in ("administrator", "manager", "viewer"):
            username, password = "browser-" + uuid4().hex, token_urlsafe(24)
            user = create_account(session, username, password, [role])
            entries[role] = {"id": str(user.id), "username": username, "password": password}
        with target_file.open("x", encoding="utf-8") as output:
            json.dump(entries, output)


if __name__ == "__main__":
    main()
