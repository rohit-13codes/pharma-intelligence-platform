from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, make_url
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://piap@127.0.0.1:5432/piap"
    )
    database_password: SecretStr | None = None
    piap_request_logs: bool = False
    piap_backup_status: Path | None = None
    piap_env: Literal["local", "staging", "cloud"] = "local"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    auth_email_mode: Literal["disabled", "smtp"] = "disabled"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_transport: Literal["starttls", "tls", "loopback"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""
    mail_token_key: SecretStr | None = None
    forecast_artifact: Path | None = None
    demand_artifact: Path | None = None
    auth_signing_key: SecretStr | None = None
    auth_secure_cookies: bool = False
    auth_origins: str = "http://127.0.0.1:5173,http://127.0.0.1:8000"
    auth_local_email: bool = False
    auth_email_app_url: str = "http://127.0.0.1:5173"
    trusted_hosts: str = "127.0.0.1,localhost,testserver"


def validate_deployment():
    config = settings
    if config.db_pool_size < 1 or config.db_max_overflow < 0:
        raise RuntimeError("Invalid database pool limits.")
    if config.auth_email_mode == "smtp":
        local_transport = config.smtp_transport == "loopback"
        valid_local = config.piap_env == "local" and config.smtp_host in ("127.0.0.1", "localhost", "::1")
        url = urlsplit(config.auth_email_app_url)
        if (config.auth_local_email or not config.smtp_host or not config.smtp_from
                or any(character in config.smtp_from for character in "\r\n")
                or not config.mail_token_key or len(config.mail_token_key.get_secret_value()) < 32
                or bool(config.smtp_username) != bool(config.smtp_password)
                or local_transport and (not valid_local or bool(config.smtp_username))
                or not url.hostname or url.username or url.password or url.query or url.fragment
                or url.path not in ("", "/")
                or url.scheme != "https" and not (
                    local_transport and url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
                )):
            raise RuntimeError("Invalid account email configuration.")
    if config.piap_env != "local":
        origins = [urlsplit(value.strip()) for value in config.auth_origins.split(",")]
        hosts = {host.strip() for host in config.trusted_hosts.split(",")}
        if (not config.auth_secure_cookies or config.auth_local_email
                or not config.auth_signing_key or len(config.auth_signing_key.get_secret_value().encode()) < 32
                or not all(origin.scheme == "https" and origin.hostname in hosts
                           and not origin.path and not origin.query and not origin.fragment
                           and not origin.username and not origin.password for origin in origins)
                or any(not host or "*" in host for host in hosts)
                or not config.database_password and not make_url(config.database_url.get_secret_value()).password):
            raise RuntimeError("Staging or cloud security configuration is incomplete.")


secrets_path = Path("/run/secrets")
settings = Settings(_secrets_dir=secrets_path if secrets_path.is_dir() else None)
database_url = make_url(settings.database_url.get_secret_value())
if settings.database_password:
    database_url = database_url.set(password=settings.database_password.get_secret_value())
engine = create_engine(
    database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_pre_ping=True,
    pool_timeout=5,
    hide_parameters=True,
    connect_args={"connect_timeout": 5},
)
SessionLocal = sessionmaker(bind=engine)


def database_unavailable(error):
    return isinstance(error, (OperationalError, TimeoutError)) or (
        isinstance(error, DBAPIError) and getattr(error.orig, "sqlstate", None) in ("57014", "55P03")
    )
