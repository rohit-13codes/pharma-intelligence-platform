from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from logging import getLogger
from time import perf_counter
from secrets import token_urlsafe
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, TimeoutError
from starlette.middleware.base import BaseHTTPMiddleware

from piap.db import SessionLocal, database_unavailable, settings
from piap.permissions import POLICY
from piap.observability import record as record_request
from piap.security_models import AuditEvent, LoginSession, RolePermission, User, UserRole

ACCESS_COOKIE = "piap_access"
REFRESH_COOKIE = "piap_refresh"
ACCESS_SECONDS = 300
SESSION_SECONDS = 8 * 60 * 60
ISSUER = "piap"
AUDIENCE = "piap-api"
HASHER = PasswordHasher()
DUMMY_HASH = HASHER.hash(token_urlsafe(32))
PUBLIC = {("GET", "/api/health"), ("GET", "/api/live"), ("POST", "/api/auth/login"),
          ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout")}
PUBLIC.update(("POST", "/api/auth/" + action) for action in (
    "register", "verify-email", "resend-verification", "forgot-password", "reset-password",
))
SAFE = {"GET", "HEAD", "OPTIONS"}
logger = getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def digest(value):
    return sha256(value.encode()).hexdigest()


def signing_key():
    key = settings.auth_signing_key
    if key is None or len(key.get_secret_value().encode()) < 32:
        raise HTTPException(503, "Authentication is unavailable")
    return key.get_secret_value()


def origins():
    return [origin.strip() for origin in settings.auth_origins.split(",") if origin.strip()]


def require_origin(request):
    if request.headers.get("origin") not in origins():
        raise HTTPException(403, "Request origin is not allowed")


def unauthorized():
    return HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})


def encode_access(user_id, session_id, expires_at):
    issued = now()
    return jwt.encode({
        "sub": str(user_id), "sid": str(session_id), "iss": ISSUER, "aud": AUDIENCE,
        "iat": issued, "exp": min(issued + timedelta(seconds=ACCESS_SECONDS), expires_at),
    }, signing_key(), algorithm="HS256")


def token_identity(token):
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
                            options={"require": ["sub", "sid", "iss", "aud", "iat", "exp"]})
        return UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, TypeError, ValueError, AttributeError):
        raise unauthorized() from None


def user_access(session, user_id):
    roles = list(session.scalars(select(UserRole.role).where(UserRole.user_id == user_id).order_by(UserRole.role)))
    permissions = set(session.scalars(select(RolePermission.permission).where(RolePermission.role.in_(roles))))
    return roles, permissions


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    session_id: UUID
    username: str
    roles: list[str]
    permissions: set[str]


def demand(principal, permission):
    if permission not in principal.permissions:
        raise HTTPException(403, "Permission denied")


def authorize_request(request: Request):
    endpoint = request.scope.get("endpoint")
    action = getattr(endpoint, "__name__", "")
    request.state.action = action
    if (request.method, request.url.path) in PUBLIC:
        return
    permission = POLICY.get(action)
    if not permission:
        raise HTTPException(403, "Permission denied")
    authorization = request.headers.get("authorization")
    if authorization is not None:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise unauthorized()
    else:
        token = request.cookies.get(ACCESS_COOKIE)
        if request.method not in SAFE and token:
            require_origin(request)
    if not token:
        raise unauthorized()
    user_id, session_id = token_identity(token)
    with SessionLocal() as session:
        user = session.get(User, user_id)
        login_session = session.get(LoginSession, session_id)
        if (user is None or not user.can_sign_in or login_session is None or login_session.user_id != user_id
                or login_session.revoked_at is not None or login_session.expires_at <= now()):
            raise unauthorized()
        roles, permissions = user_access(session, user_id)
        principal = Principal(user_id, session_id, user.username, roles, permissions)
    request.state.principal = principal
    if permission != "authenticated":
        demand(principal, permission)


def audit(session, request, action, resource, resource_id=None, *, actor_id=None, before=None, after=None,
          outcome="success"):
    """Callers supply explicit business fields. Raw request bodies are never recorded."""
    principal = getattr(request.state, "principal", None)
    session.add(AuditEvent(
        actor_id=actor_id or (principal.user_id if principal else None),
        correlation_id=request.state.correlation_id, action=action, resource=resource,
        resource_id=str(resource_id)[:100] if resource_id is not None else None,
        outcome=outcome, before=before, after=after,
    ))


class RequestIntegrity(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request.state.correlation_id = uuid4()
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            if request.url.path.startswith("/api/"):
                record_request(request, status, (perf_counter() - started) * 1000)
        response.headers["X-Request-ID"] = str(request.state.correlation_id)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        action = getattr(request.state, "action", "")
        if (action and action not in {"health", "login", "refresh", "logout"}
                and (request.method not in SAFE or action == "download")
                and not (getattr(request.state, "detailed_audit", False) and response.status_code < 400)):
            from starlette.concurrency import run_in_threadpool

            def record():
                identifiers = request.path_params
                with SessionLocal.begin() as session:
                    audit(session, request, action, request.scope["route"].path,
                          next(iter(identifiers.values()), None),
                          outcome="success" if response.status_code < 400 else "denied" if
                          response.status_code in {401, 403} else "failed",
                          after={"http_status": response.status_code})

            try:
                await run_in_threadpool(record)
            except (DBAPIError, TimeoutError) as error:
                if not database_unavailable(error):
                    raise
                logger.error("Supplemental audit unavailable for request %s", request.state.correlation_id)
        return response
