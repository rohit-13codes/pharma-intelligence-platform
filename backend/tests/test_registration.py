import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from piap import registration
from piap.db import SessionLocal, settings
from piap.main import app
from piap.security import digest, now
from piap.security_models import AccountToken, User

ORIGIN = "http://127.0.0.1:5173"
AUTH = "/api/auth/"


@pytest.fixture
def account_flow(monkeypatch, tmp_path, signing_configuration):
    monkeypatch.setattr(settings, "auth_local_email", True)
    monkeypatch.setattr(settings, "auth_email_app_url", ORIGIN)
    monkeypatch.setattr(registration, "ROOT", tmp_path)
    with TestClient(app, headers={"Origin": ORIGIN}, client=(uuid4().hex, 50000)) as api:
        yield api, tmp_path / ".local" / "auth-mail"


def applicant():
    username = "test-" + uuid4().hex
    password = token_urlsafe(18)
    return {"username": username, "full_name": "Example Applicant",
            "email": username + "@example.test", "password": password, "confirm_password": password}


def mail_tokens(outbox, email, purpose):
    return [message["link"].split(f"#{purpose}=", 1)[1]
            for path in outbox.glob("*.json") if (message := json.loads(path.read_text()))["to"] == email
            and f"#{purpose}=" in message["link"]]


def credentials(body):
    return {key: body[key] for key in ("username", "password")}


def test_verified_registration_approval_and_reset(account_flow, regression_admin, make_actor, monkeypatch):
    api, outbox = account_flow
    body = applicant()
    password = token_urlsafe(18)
    admin = {"Authorization": regression_admin["bearer"]}
    viewer = {"Authorization": make_actor("viewer")["bearer"]}
    assert api.post(AUTH + "register", json={**body, "confirm_password": password}).status_code == 422
    result = api.post(AUTH + "register", json=body)
    assert result.status_code == 201
    assert result.json()["delivery"] == "local-development"
    assert api.post(AUTH + "register", json={**body, "username": body["username"].upper(),
                                           "email": "other-" + body["email"]}).status_code == 409
    assert api.post(AUTH + "register", json={**body, "username": body["username"] + "-other",
                                           "email": body["email"].upper()}).status_code == 409
    token, = mail_tokens(outbox, body["email"], "verify")
    verification = {"token": token, "password": body["password"]}
    with SessionLocal() as db:
        stored = db.get(AccountToken, digest(token))
        assert stored and db.get(AccountToken, token) is None
    listing = api.get(AUTH + "registrations", params={"q": body["username"]}, headers=admin)
    entry, = listing.json()["items"]
    assert entry["registration_status"] == "unverified"
    review = AUTH + "registrations/" + entry["id"]
    assert api.get(AUTH + "registrations", headers=viewer).status_code == 403
    assert api.put(review, json={"decision": "approved"}, headers=admin).status_code == 409
    override = {"active": True, "roles": ["administrator"]}
    assert api.put(AUTH + "users/" + entry["id"], json=override, headers=admin).status_code == 409
    assert api.post(AUTH + "login", json=credentials(body)).status_code == 403
    assert api.post(AUTH + "verify-email", json={**verification, "password": password}).status_code == 400
    assert api.post(AUTH + "verify-email", json=verification).status_code == 200
    assert api.post(AUTH + "verify-email", json=verification).status_code == 400
    denied = api.post(AUTH + "login", json=credentials(body))
    assert denied.status_code == 403 and "pending" in denied.json()["detail"]
    assert api.post(AUTH + "refresh").status_code == 401
    assert api.get("/api/dashboard").status_code == 401
    assert api.put(review, json={"decision": "approved"}, headers=viewer).status_code == 403
    assert api.put(review, json={"decision": "approved"}, headers=admin).status_code == 200
    assert api.put(review, json={"decision": "rejected"}, headers=admin).status_code == 409
    login = api.post(AUTH + "login", json=credentials(body))
    assert login.json()["roles"] == ["viewer"]
    assert api.get("/api/dashboard").status_code == 200
    assert api.get(AUTH + "users").status_code == 403

    old_session = api.cookies.get("piap_access")
    forgot = api.post(AUTH + "forgot-password", json={"email": body["email"]})
    unknown = api.post(AUTH + "forgot-password", json={"email": "unknown-" + body["email"]})
    assert forgot.status_code == unknown.status_code == 202
    assert forgot.json() == unknown.json()
    reset, = mail_tokens(outbox, body["email"], "reset")
    change = {"password": password, "confirm_password": password, "token": reset}
    assert api.post(AUTH + "reset-password", json={**change, "token": token}).status_code == 400
    with monkeypatch.context() as clock:
        clock.setattr(registration, "now", lambda: now() + timedelta(minutes=31))
        assert api.post(AUTH + "reset-password", json=change).status_code == 400
    assert api.post(AUTH + "forgot-password", json={"email": body["email"]}).status_code == 202
    fresh, = set(mail_tokens(outbox, body["email"], "reset")) - {reset}
    change["token"] = fresh

    def reset_in_parallel():
        with TestClient(app, headers={"Origin": ORIGIN}) as other:
            return other.post(AUTH + "reset-password", json=change).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = [executor.submit(reset_in_parallel) for _ in range(2)]
        assert sorted(attempt.result() for attempt in attempts) == [204, 400]
    assert api.post(AUTH + "reset-password", json=change).status_code == 400
    assert api.get("/api/dashboard", headers={"Authorization": "Bearer " + old_session}).status_code == 401
    assert api.post(AUTH + "login", json=credentials(body)).status_code == 401
    assert api.post(AUTH + "login", json={**credentials(body), "password": password}).status_code == 200


def test_expiry_resend_rejection_and_registration_limit(account_flow, regression_admin, monkeypatch):
    api, outbox = account_flow
    body = applicant()
    admin = {"Authorization": regression_admin["bearer"]}
    assert api.post(AUTH + "register", json=body, headers={"Origin": "http://localhost:9999"}).status_code == 403
    assert api.post(AUTH + "register", json=body).status_code == 201
    expired, = mail_tokens(outbox, body["email"], "verify")
    verify = {"token": expired, "password": body["password"]}
    with monkeypatch.context() as clock:
        clock.setattr(registration, "now", lambda: now() + timedelta(hours=25))
        assert api.post(AUTH + "verify-email", json=verify).status_code == 400
    assert api.post(AUTH + "resend-verification", json={"email": body["email"]}).status_code == 202
    fresh, = set(mail_tokens(outbox, body["email"], "verify")) - {expired}
    assert api.post(AUTH + "verify-email", json={**verify, "token": fresh}).status_code == 200

    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.username == body["username"]))
    review = AUTH + f"registrations/{user_id}"
    assert api.put(review, json={"decision": "rejected"}, headers=admin).status_code == 200
    denied = api.post(AUTH + "login", json=credentials(body))
    assert denied.status_code == 403 and "rejected" in denied.json()["detail"]
    assert api.put(review, json={"decision": "approved"}, headers=admin).status_code == 409
    assert api.get("/api/dashboard").status_code == 401

    for _ in range(4):
        assert api.post(AUTH + "register", json=body).status_code == 409
    throttled = api.post(AUTH + "register", json=applicant())
    assert throttled.status_code == 429 and throttled.headers["Retry-After"] == "900"
