"""Exercise account delivery against a loopback SMTP peer."""
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
import re
from secrets import token_urlsafe
from socketserver import StreamRequestHandler, TCPServer
from threading import Thread
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from piap.account_mail import deliver_one
from piap.db import SessionLocal, settings
from piap.main import app
from piap.security import now
from piap.security_models import AccountMail, User

ORIGIN = "http://127.0.0.1:5173"


class Receiver(StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 local verification receiver\r\n")
        while line := self.rfile.readline():
            command = line.split(maxsplit=1)[0].upper()
            if command == b"DATA":
                self.wfile.write(b"354 End with a dot\r\n")
                data = bytearray()
                while (line := self.rfile.readline()) not in (b"", b".\r\n"):
                    data.extend(line)
                if self.server.reject_once:
                    self.server.reject_once = False
                    self.wfile.write(b"451 Temporary verification refusal\r\n")
                else:
                    self.server.delivered.append(BytesParser(policy=policy.default).parsebytes(data))
                    self.wfile.write(b"250 Accepted\r\n")
            elif command == b"QUIT":
                self.wfile.write(b"221 Closing\r\n")
                return
            else:
                self.wfile.write(b"250 OK\r\n")


@contextmanager
def receiver():
    with TCPServer(("127.0.0.1", 0), Receiver) as server:
        server.delivered = []
        server.reject_once = True
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def link_token(message, purpose):
    match = re.search(rf"#{purpose}=([a-f0-9]{{64}})", message.get_content())
    assert match
    return match.group(1)


def test_smtp_retry_verification_approval_and_reset(monkeypatch, regression_admin):
    username = "smtp-" + uuid4().hex
    email = username + "@example.test"
    password, replacement = token_urlsafe(24), token_urlsafe(24)
    admin = {"Authorization": regression_admin["bearer"]}
    with receiver() as smtp:
        for field, value in {
            "auth_email_mode": "smtp", "auth_email_app_url": ORIGIN,
            "smtp_host": "127.0.0.1", "smtp_port": smtp.server_address[1],
            "smtp_transport": "loopback", "smtp_from": "piap@example.test",
            "mail_token_key": SecretStr(token_urlsafe(48)),
        }.items():
            monkeypatch.setattr(settings, field, value)
        with TestClient(app, client=(uuid4().hex, 40000), headers={"Origin": ORIGIN}) as api:
            result = api.post("/api/auth/register", json={
                "full_name": "Example SMTP Applicant", "email": email, "username": username,
                "password": password, "confirm_password": password,
            })
            assert result.status_code == 201 and result.json()["delivery"] == "queued"
            assert deliver_one() and not smtp.delivered
            with SessionLocal.begin() as db:
                queued = db.scalar(select(AccountMail).where(AccountMail.recipient == email))
                assert queued.attempts == 1 and queued.next_attempt_at > now()
                queued.next_attempt_at = now()
            assert deliver_one()
            token = link_token(smtp.delivered[-1], "verify")
            verification = {"token": token, "password": password}
            assert api.post("/api/auth/verify-email", json=verification).status_code == 200
            assert api.post("/api/auth/verify-email", json=verification).status_code == 400
            with SessionLocal() as db:
                user_id = db.scalar(select(User.id).where(User.email == email))
            assert api.put(f"/api/auth/registrations/{user_id}", json={"decision": "approved"},
                           headers=admin).status_code == 200
            assert deliver_one()
            assert smtp.delivered[-1]["Subject"] == "Your PIAP account was approved"
            assert api.post("/api/auth/forgot-password", json={"email": email}).status_code == 202
            assert deliver_one()
            reset = {"token": link_token(smtp.delivered[-1], "reset"),
                     "password": replacement, "confirm_password": replacement}
            assert api.post("/api/auth/reset-password", json=reset).status_code == 204
            assert api.post("/api/auth/reset-password", json=reset).status_code == 400
            assert api.get("/api/operations/status").status_code == 401
            snapshot = api.get("/api/operations/status", headers=admin)
            assert snapshot.status_code == 200
            assert snapshot.json()["database_pool"]["size"] > 0
            assert snapshot.json()["resident_bytes"] > 0
            assert password not in snapshot.text and token not in snapshot.text


def test_staging_startup_and_runtime_readiness(monkeypatch):
    import pytest
    from sqlalchemy import text

    monkeypatch.setattr(settings, "piap_env", "staging")
    monkeypatch.setattr(settings, "auth_origins", "https://localhost:8443")
    monkeypatch.setattr(settings, "auth_secure_cookies", False)
    with pytest.raises(RuntimeError, match="security configuration"):
        with TestClient(app):
            pass

    monkeypatch.setattr(settings, "auth_secure_cookies", True)
    with SessionLocal() as db:
        privileged = db.scalar(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')"))
    with TestClient(app) as api:
        result = api.get("/api/health")
        assert result.status_code == (503 if privileged else 200)
        assert api.get("/api/live").status_code == 200
