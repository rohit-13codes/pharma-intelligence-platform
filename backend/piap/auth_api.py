from datetime import date, timedelta
from secrets import token_urlsafe
from uuid import UUID

from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from piap.db import settings
from piap.operations import Database, Page, encode, paginate
from piap.permissions import DEFAULT_ROLES
from piap.security import (
    ACCESS_COOKIE, ACCESS_SECONDS, DUMMY_HASH, HASHER, REFRESH_COOKIE, SESSION_SECONDS,
    audit, digest, encode_access, now, require_origin, signing_key, unauthorized, user_access,
)
from piap.security_models import AccountToken, AuditEvent, LoginLimit, LoginSession, RefreshToken, Role, RolePermission, User, UserRole
from piap.security_schemas import AccountChange, Credentials, NewUser, PasswordChange, PermissionChange

router = APIRouter(prefix="/api/auth", tags=["Authentication and administration"])
WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5


def verify_password(password, hashed):
    try:
        return HASHER.verify(hashed, password)
    except VerifyMismatchError:
        return False


def account(session, user):
    roles, permissions = user_access(session, user.id)
    return {"id": str(user.id), "username": user.username, "active": user.active,
            "roles": roles, "permissions": sorted(permissions),
            "registration_status": user.registration_status}


def revoke_user_sessions(session, user_id):
    session.execute(update(LoginSession).where(LoginSession.user_id == user_id, LoginSession.revoked_at.is_(None))
                    .values(revoked_at=now()))


def clear(response):
    for cookie, path in [(ACCESS_COOKIE, "/api"), (REFRESH_COOKIE, "/api/auth")]:
        response.delete_cookie(cookie, path=path, httponly=True, secure=settings.auth_secure_cookies, samesite="strict")


def issue_cookies(session, response, login_session):
    token = token_urlsafe(48)
    session.add(RefreshToken(digest=digest(token), session_id=login_session.id))
    scope = {"httponly": True, "secure": settings.auth_secure_cookies, "samesite": "strict"}
    remaining = max(0, int((login_session.expires_at - now()).total_seconds()))
    response.set_cookie(ACCESS_COOKIE, encode_access(login_session.user_id, login_session.id, login_session.expires_at),
                        max_age=min(remaining, ACCESS_SECONDS), path="/api", **scope)
    response.set_cookie(REFRESH_COOKIE, token, max_age=remaining, path="/api/auth", **scope)


def create_account(session, username, password, roles):
    if not set(roles) <= DEFAULT_ROLES.keys():
        raise HTTPException(422, "Unknown role")
    user_id = session.scalar(insert(User).values(username=username.lower(), password_hash=HASHER.hash(password),
                                                active=True).on_conflict_do_nothing(index_elements=[User.username])
                             .returning(User.id))
    if user_id is None:
        raise HTTPException(409, "Account already exists")
    session.add_all(UserRole(user_id=user_id, role=role) for role in sorted(set(roles)))
    session.flush()
    return session.get(User, user_id)


@router.post("/login", max_body_size=4096)
def login(body: Credentials, request: Request, response: Response, session: Database):
    require_origin(request)
    signing_key()
    moment = now()
    username = body.username.lower()
    client = request.client.host if request.client else "unknown"
    keys = sorted((digest("peer:" + client), digest("account:" + username)))
    blocked = False
    user = None
    registration_message = None
    with session.begin():
        limits = []
        for key in keys:
            session.execute(insert(LoginLimit).values(key=key, window_start=moment, failures=0)
                            .on_conflict_do_nothing(index_elements=[LoginLimit.key]))
            limit = session.get(LoginLimit, key, with_for_update=True)
            if limit.window_start + WINDOW <= moment:
                limit.window_start, limit.failures = moment, 0
            limits.append(limit)
        blocked = any(limit.failures >= MAX_FAILURES for limit in limits)
        if not blocked:
            candidate = session.scalar(select(User).where(User.username == username).with_for_update())
            valid = verify_password(body.password.get_secret_value(), candidate.password_hash if candidate else DUMMY_HASH)
            if candidate and candidate.can_sign_in and valid:
                user = candidate
                if HASHER.check_needs_rehash(user.password_hash):
                    user.password_hash = HASHER.hash(body.password.get_secret_value())
                login_session = LoginSession(user_id=user.id, expires_at=moment + timedelta(seconds=SESSION_SECONDS))
                session.add(login_session)
                session.flush()
                issue_cookies(session, response, login_session)
                result = {**account(session, user), "session_expires_at": login_session.expires_at}
            else:
                for limit in limits:
                    limit.failures += 1
                if valid and candidate:
                    registration_message = {
                        "unverified": "Verify your email before signing in.",
                        "pending": "Your account is pending administrator approval.",
                        "rejected": "Your registration was rejected. Contact an administrator.",
                    }.get(candidate.registration_status)
        audit(session, request, "login", "session", actor_id=user.id if user else None,
              outcome="success" if user else "denied")
    if blocked:
        raise HTTPException(429, "Authentication failed", headers={"Retry-After": "900"})
    if registration_message:
        raise HTTPException(403, registration_message)
    if user is None:
        raise HTTPException(401, "Authentication failed")
    return result


def current_refresh(session, request):
    value = request.cookies.get(REFRESH_COOKIE)
    if not value or len(value) > 100:
        return None, None
    token = session.get(RefreshToken, digest(value))
    if token is None:
        return None, None
    login_session = session.get(LoginSession, token.session_id, with_for_update=True)
    session.refresh(token)
    return token, login_session


@router.post("/refresh", max_body_size=4096)
def refresh(request: Request, response: Response, session: Database):
    require_origin(request)
    signing_key()
    result = None
    with session.begin():
        token, login_session = current_refresh(session, request)
        if login_session and login_session.revoked_at is None and login_session.expires_at > now():
            user = session.get(User, login_session.user_id)
            if token.used_at is not None:
                login_session.revoked_at = now()
                audit(session, request, "refresh_reuse", "session", login_session.id, actor_id=user.id, outcome="denied")
            elif user.can_sign_in:
                token.used_at = now()
                issue_cookies(session, response, login_session)
                result = {**account(session, user), "session_expires_at": login_session.expires_at}
    if result is None:
        raise unauthorized()
    return result


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: Database):
    require_origin(request)
    with session.begin():
        _, login_session = current_refresh(session, request)
        if login_session and login_session.revoked_at is None:
            login_session.revoked_at = now()
            audit(session, request, "logout", "session", login_session.id, actor_id=login_session.user_id)
    clear(response)


@router.get("/profile")
def profile(request: Request, session: Database):
    principal = request.state.principal
    current = session.get(LoginSession, principal.session_id)
    return {**account(session, session.get(User, principal.user_id)), "session_expires_at": current.expires_at}


@router.post("/password", status_code=204, max_body_size=4096)
def change_password(body: PasswordChange, request: Request, response: Response, session: Database):
    with session.begin():
        user = session.get(User, request.state.principal.user_id, with_for_update=True)
        if not verify_password(body.current_password.get_secret_value(), user.password_hash):
            raise HTTPException(400, "Password change failed")
        user.password_hash = HASHER.hash(body.new_password.get_secret_value())
        revoke_user_sessions(session, user.id)
        session.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == "reset"))
        audit(session, request, "change_password", "user", user.id)
        request.state.detailed_audit = True
    clear(response)


@router.get("/users")
def list_users(session: Database, page: Page):
    users = session.scalars(select(User).where(User.username.icontains(page.q, autoescape=True))
                            .order_by(User.username).offset((page.page - 1) * page.size).limit(page.size)).all()
    total = session.scalar(select(func.count()).select_from(User).where(User.username.icontains(page.q, autoescape=True)))
    return {"items": [account(session, user) for user in users], "total": total, "page": page.page, "size": page.size}


@router.post("/users", status_code=201)
def create_user(body: NewUser, request: Request, session: Database):
    with session.begin():
        user = create_account(session, body.username, body.password.get_secret_value(), body.roles)
        details = account(session, user)
        audit(session, request, "create_user", "user", user.id, after=details)
        request.state.detailed_audit = True
        return details


@router.put("/users/{user_id}")
def edit_user(user_id: UUID, body: AccountChange, request: Request, session: Database):
    if not set(body.roles) <= DEFAULT_ROLES.keys():
        raise HTTPException(422, "Unknown role")
    if user_id == request.state.principal.user_id:
        raise HTTPException(409, "Use a different administrator to change your account access")
    with session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(775051)"))
        user = session.get(User, user_id, with_for_update=True)
        if user is None:
            raise HTTPException(404, "Account not found")
        if user.registration_status not in (None, "approved"):
            raise HTTPException(409, "Use the registration review dashboard for this account")
        before = account(session, user)
        removals = "administrator" in before["roles"] and user.active and (
            not body.active or "administrator" not in body.roles)
        if removals and session.scalar(select(func.count()).select_from(UserRole)
                                       .join(User, User.id == UserRole.user_id)
                                       .where(UserRole.role == "administrator", User.active)) <= 1:
            raise HTTPException(409, "An active administrator is required")
        session.execute(delete(UserRole).where(UserRole.user_id == user.id))
        session.add_all(UserRole(user_id=user.id, role=role) for role in sorted(set(body.roles)))
        if user.active and not body.active:
            session.execute(delete(AccountToken).where(AccountToken.user_id == user.id))
        user.active = body.active
        session.flush()
        revoke_user_sessions(session, user.id)
        after = account(session, user)
        audit(session, request, "edit_user", "user", user.id, before=before, after=after)
        request.state.detailed_audit = True
        return after


@router.get("/roles")
def list_roles(session: Database):
    return [{"role": role, "permissions": list(session.scalars(select(RolePermission.permission)
             .where(RolePermission.role == role).order_by(RolePermission.permission)))}
            for role in session.scalars(select(Role.code).order_by(Role.code))]


@router.put("/roles/{role}")
def edit_role(role: str, body: PermissionChange, request: Request, session: Database):
    if role not in DEFAULT_ROLES or role == "administrator":
        raise HTTPException(422, "This role cannot be edited")
    grants = set(body.permissions)
    if not grants <= DEFAULT_ROLES["administrator"] - {"users.manage", "roles.manage", "audit.read"}:
        raise HTTPException(422, "Permission cannot be delegated to this role")
    with session.begin():
        session.get(Role, role, with_for_update=True)
        before = sorted(session.scalars(select(RolePermission.permission).where(RolePermission.role == role)))
        session.execute(delete(RolePermission).where(RolePermission.role == role))
        session.add_all(RolePermission(role=role, permission=grant) for grant in sorted(grants))
        after = {"role": role, "permissions": sorted(grants)}
        audit(session, request, "edit_role", "role", role, before={"permissions": before}, after=after)
        request.state.detailed_audit = True
        return after


@router.get("/audit")
def audit_log(session: Database, page: Page, action: str = "", actor: UUID | None = None,
              start: date | None = None, end: date | None = None):
    stmt = select(AuditEvent)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if actor:
        stmt = stmt.where(AuditEvent.actor_id == actor)
    day = func.date(func.timezone("UTC", AuditEvent.occurred_at))
    if start:
        stmt = stmt.where(day >= start)
    if end:
        stmt = stmt.where(day <= end)
    return paginate(session, stmt.order_by(AuditEvent.id.desc()), page)
