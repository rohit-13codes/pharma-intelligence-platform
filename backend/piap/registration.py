"""Self-service account lifecycle and the opt-in local-only email outbox."""

import json
from datetime import timedelta
from secrets import token_urlsafe
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from piap.account_mail import enqueue, smtp_enabled
from piap.auth_api import WINDOW, clear, revoke_user_sessions, verify_password
from piap.db import ROOT, settings
from piap.operations import Database, Page, paginate, search
from piap.security import DUMMY_HASH, HASHER, audit, digest, now, require_origin
from piap.security_models import AccountToken, LoginLimit, User, UserRole
from piap.security_schemas import EmailRequest, PasswordReset, Registration, RegistrationReview, Verification

router = APIRouter(prefix="/api/auth", tags=["Registration"])
LIFETIME = {"verify": timedelta(hours=24), "reset": timedelta(minutes=30)}


def local_email_url():
    if settings.auth_local_email:
        url = urlsplit(settings.auth_email_app_url)
        if (url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")
                and url.username is None and url.password is None and url.path in ("", "/")
                and not url.query and not url.fragment):
            return settings.auth_email_app_url.rstrip("/")
    raise HTTPException(503, "Account email is unavailable")


def deliver_local(base_url, email, purpose, token):
    outbox = ROOT / ".local" / "auth-mail"
    try:
        outbox.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Publish only complete messages. This directory is never served over HTTP.
        message = outbox / (uuid4().hex + ".tmp")
        with message.open("x", encoding="utf-8") as handle:
            json.dump({
                "delivery": "LOCAL DEVELOPMENT ONLY - no email sent",
                "to": email,
                "subject": "Verify your PIAP email" if purpose == "verify" else "Reset your PIAP password",
                "link": f"{base_url}/#{purpose}={token}",
            }, handle, indent=2)
        message.rename(message.with_suffix(".json"))
    except OSError:
        raise HTTPException(503, "Local account email could not be written. Request a new link.") from None


def limit_request(session, request, action, maximum, recipient=None):
    require_origin(request)
    peer = request.client.host if request.client else "unknown"
    keys = [digest(f"self-service:{action}:peer:{peer}")]
    if recipient:
        keys.append(digest(f"self-service:{action}:recipient:{recipient}"))
    moment = now()
    with session.begin():
        for key in sorted(keys):
            session.execute(insert(LoginLimit).values(key=key, window_start=moment, failures=0)
                            .on_conflict_do_nothing(index_elements=[LoginLimit.key]))
            limit = session.get(LoginLimit, key, with_for_update=True)
            if limit.window_start + WINDOW <= moment:
                limit.window_start, limit.failures = moment, 0
            if limit.failures >= maximum:
                raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": "900"})
            limit.failures += 1


def issue(session, user_id, email, purpose):
    moment = now()
    session.execute(delete(AccountToken).where(AccountToken.user_id == user_id, AccountToken.expires_at <= moment))
    expires = moment + LIFETIME[purpose]
    token = enqueue(session, email, purpose, expires) if smtp_enabled() else token_urlsafe(48)
    session.add(AccountToken(digest=digest(token), user_id=user_id, purpose=purpose,
                             expires_at=expires))
    return token


def token_user(session, value, purpose):
    key = digest(value.get_secret_value())
    user_id = session.scalar(select(AccountToken.user_id).where(AccountToken.digest == key,
                             AccountToken.purpose == purpose))
    if user_id is None:
        return None
    # Every issuance and consumer serializes on the account before modifying its tokens.
    user = session.get(User, user_id, with_for_update=True)
    valid = session.scalar(select(AccountToken.digest).where(
        AccountToken.digest == key, AccountToken.expires_at > now()))
    return user if valid else None


def consume(session, user, purpose):
    session.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == purpose))


@router.post("/register", status_code=201, max_body_size=4096)
def register(body: Registration, request: Request, session: Database):
    limit_request(session, request, "register", 5)
    url = None if smtp_enabled() else local_email_url()
    email = body.email.lower()
    with session.begin():
        user_id = session.scalar(insert(User).values(
            username=body.username.lower(), full_name=body.full_name, email=email,
            password_hash=HASHER.hash(body.password.get_secret_value()), active=False,
            registration_status="unverified",
        ).on_conflict_do_nothing().returning(User.id))
        if user_id is None:
            raise HTTPException(409, "That username or email is already in use.")
        token = issue(session, user_id, email, "verify")
        audit(session, request, "register", "user", user_id)
        request.state.detailed_audit = True
    if url:
        deliver_local(url, email, "verify", token)
    return {"message": "Account created. Open your verification link to continue.", "delivery": "local-development" if url else "queued"}


@router.post("/verify-email", max_body_size=4096)
def verify_email(body: Verification, request: Request, session: Database):
    limit_request(session, request, "verify", 10)
    with session.begin():
        user = token_user(session, body.token, "verify")
        valid = verify_password(body.password.get_secret_value(), user.password_hash if user else DUMMY_HASH)
        if user is None or user.registration_status != "unverified" or not valid:
            raise HTTPException(400, "Verification failed. Check your password or request a new link.")
        consume(session, user, "verify")
        user.registration_status = "pending"
        user.email_verified_at = now()
        audit(session, request, "verify_email", "user", user.id)
        request.state.detailed_audit = True
    return {"message": "Email verified. Your account is pending administrator approval."}


def can_reset(user):
    return user.can_sign_in or user.registration_status in ("unverified", "pending")


def request_link(body, request, session, purpose):
    limit_request(session, request, f"link:{purpose}", 5, recipient=body.email.lower())
    url = None if smtp_enabled() else local_email_url()
    email = body.email.lower()
    token = None
    with session.begin():
        user = session.scalar(select(User).where(User.email == email).with_for_update())
        if user and (user.registration_status == "unverified" if purpose == "verify" else can_reset(user)):
            token = issue(session, user.id, email, purpose)
    if token and url:
        try:
            deliver_local(url, email, purpose, token)
        except HTTPException:
            # Keep recovery responses uniform even when a particular message cannot be written.
            with session.begin():
                audit(session, request, "local_email_write", "account_email", outcome="failed")
    return {"message": "If the account is eligible, a link will be created.", "delivery": "local-development" if url else "queued"}


@router.post("/resend-verification", status_code=202, max_body_size=4096)
def resend_verification(body: EmailRequest, request: Request, session: Database):
    return request_link(body, request, session, "verify")


@router.post("/forgot-password", status_code=202, max_body_size=4096)
def forgot_password(body: EmailRequest, request: Request, session: Database):
    return request_link(body, request, session, "reset")


@router.post("/reset-password", status_code=204, max_body_size=4096)
def reset_password(body: PasswordReset, request: Request, response: Response, session: Database):
    limit_request(session, request, "reset", 10)
    with session.begin():
        user = token_user(session, body.token, "reset")
        if user is None or not can_reset(user):
            raise HTTPException(400, "This reset link is invalid or expired. Request a new link.")
        consume(session, user, "reset")
        user.password_hash = HASHER.hash(body.password.get_secret_value())
        revoke_user_sessions(session, user.id)
        audit(session, request, "reset_password", "user", user.id)
        request.state.detailed_audit = True
    clear(response)


@router.get("/registrations")
def list_registrations(session: Database, page: Page):
    query = select(User.id, User.username, User.full_name, User.email, User.active, User.registration_status,
                   User.created_at, User.email_verified_at, User.reviewed_at).where(User.registration_status.is_not(None))
    query = search(query, page.q, User.username, User.full_name, User.email)
    query = query.order_by((User.registration_status == "pending").desc(), User.created_at.desc(), User.id)
    return paginate(session, query, page, mappings=True)


@router.put("/registrations/{user_id}")
def review_registration(user_id: UUID, body: RegistrationReview, request: Request, session: Database):
    with session.begin():
        user = session.get(User, user_id, with_for_update=True)
        if user is None or user.registration_status is None:
            raise HTTPException(404, "Registration not found")
        if user.registration_status != "pending" or user.email_verified_at is None:
            raise HTTPException(409, "Only verified registrations awaiting approval can be reviewed.")
        user.registration_status = body.decision
        user.reviewed_at = now()
        user.active = body.decision == "approved"
        if user.active:
            session.add(UserRole(user_id=user.id, role="viewer"))
            if smtp_enabled() and user.email:
                enqueue(session, user.email, "approved", now() + timedelta(days=1))
        audit(session, request, "review_registration", "user", user.id, before={"status": "pending"},
              after={"status": body.decision})
        request.state.detailed_audit = True
    return {"status": body.decision}
