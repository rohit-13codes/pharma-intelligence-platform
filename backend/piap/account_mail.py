"""Durable account SMTP delivery. Queue rows never contain raw link tokens."""
from datetime import timedelta
from email.message import EmailMessage
import hmac
import logging
import smtplib
import ssl
import time
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import select

from piap.db import SessionLocal, settings, validate_deployment
from piap.security import digest, now
from piap.security_models import AccountMail, AccountToken

logger = logging.getLogger(__name__)
SUBJECTS = {
    "verify": "Verify your PIAP email",
    "reset": "Reset your PIAP password",
    "approved": "Your PIAP account was approved",
}


def smtp_enabled():
    return settings.auth_email_mode == "smtp"


def token_for(message_id, purpose):
    key = settings.mail_token_key.get_secret_value().encode()
    return hmac.digest(key, f"piap-mail:{purpose}:{message_id}".encode(), "sha256").hex()


def enqueue(session, email, purpose, expires_at):
    message_id = uuid4()
    session.add(AccountMail(id=message_id, recipient=email, purpose=purpose, expires_at=expires_at,
                           next_attempt_at=now(), attempts=0))
    return token_for(message_id, purpose) if purpose != "approved" else None


def send(message, token):
    base = settings.auth_email_app_url.rstrip("/")
    email = EmailMessage()
    email["From"] = settings.smtp_from
    email["To"] = message.recipient
    email["Subject"] = SUBJECTS[message.purpose]
    email["Message-ID"] = f"<{message.id}@{urlsplit(base).hostname}>"
    email.set_content(
        f"Open this link to continue: {base}/#{message.purpose}={token}"
        if token else f"Your account is ready. Sign in at {base}/"
    )
    args = (settings.smtp_host, settings.smtp_port)
    context = ssl.create_default_context()
    client = (smtplib.SMTP_SSL(*args, timeout=8, context=context) if settings.smtp_transport == "tls"
              else smtplib.SMTP(*args, timeout=8))
    with client:
        if settings.smtp_transport == "starttls":
            client.starttls(context=context)
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        client.send_message(email)


def deliver_one():
    with SessionLocal.begin() as session:
        moment = now()
        message = session.scalar(select(AccountMail).where(AccountMail.next_attempt_at <= moment)
                                 .order_by(AccountMail.next_attempt_at).limit(1).with_for_update(skip_locked=True))
        if not message:
            return False
        token = token_for(message.id, message.purpose) if message.purpose != "approved" else None
        if message.expires_at <= moment or (token and not session.get(AccountToken, digest(token))):
            session.delete(message)
            return True
        try:
            send(message, token)
        except (smtplib.SMTPException, OSError) as error:
            message.attempts += 1
            # Provider responses may include message details. Log only queue metadata.
            logger.warning("account_mail_failed message_id=%s attempt=%d type=%s",
                           message.id, message.attempts, type(error).__name__)
            if message.attempts >= 5:
                session.delete(message)
            else:
                message.next_attempt_at = moment + timedelta(seconds=30 * 2 ** (message.attempts - 1))
        else:
            session.delete(message)
        return True


def main():
    from piap.db import database_unavailable
    from sqlalchemy.exc import DBAPIError, TimeoutError

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    validate_deployment()
    if not smtp_enabled():
        raise SystemExit("Set AUTH_EMAIL_MODE=smtp to run the delivery worker.")
    while True:
        try:
            if not deliver_one():
                time.sleep(2)
        except (DBAPIError, TimeoutError) as error:
            if not database_unavailable(error):
                raise
            logger.warning("account_mail_database_unavailable")
            time.sleep(5)


if __name__ == "__main__":
    main()
