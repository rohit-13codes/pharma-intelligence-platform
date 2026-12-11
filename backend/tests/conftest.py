"""Authentication fixtures for exercises against the dedicated verification database."""

from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from pydantic import SecretStr

from piap.auth_api import create_account
from piap.db import SessionLocal, settings
from piap.security import encode_access, now
from piap.security_models import LoginSession


@pytest.fixture(scope="session")
def signing_configuration():
    original = settings.auth_signing_key
    settings.auth_signing_key = SecretStr(token_urlsafe(48))
    yield
    settings.auth_signing_key = original


@pytest.fixture
def make_actor(signing_configuration):
    def create(role, *, active=True):
        username = "test-" + uuid4().hex
        password = token_urlsafe(24)
        expires = now() + timedelta(hours=1)
        with SessionLocal.begin() as session:
            user = create_account(session, username, password, [role])
            user.active = active
            login_session = LoginSession(user_id=user.id, expires_at=expires)
            session.add(login_session)
            session.flush()
            return {"username": username, "password": password, "id": user.id,
                    "session_id": login_session.id, "expires": expires,
                    "bearer": "Bearer " + encode_access(user.id, login_session.id, expires)}
    return create


@pytest.fixture
def regression_admin(make_actor):
    return make_actor("administrator")


@pytest.fixture(autouse=True)
def authenticate_legacy_test_clients(request, regression_admin):
    api = getattr(request.module, "client", None)
    if api is not None:
        api.headers["Authorization"] = regression_admin["bearer"]
        yield
        api.headers.pop("Authorization", None)
    else:
        yield
