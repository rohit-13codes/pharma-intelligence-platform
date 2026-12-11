from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, TimeoutError

from piap.auth_api import router as auth_router
from piap.registration import router as registration_router
from piap.security import RequestIntegrity, authorize_request, origins
from piap.analytics import Dashboard, dashboard
from piap.db import SessionLocal, database_unavailable, settings, validate_deployment
from piap.commerce import router as commerce_router
from piap.finance import router as finance_router
from piap.imports import router as import_router
from piap.intelligence_api import router as intelligence_router
from piap.models import Market
from piap.observability import router as observability_router
from piap.quarantine import router as quarantine_router
from piap.reports import router as reports_router
from piap.operations import router as operations_router
from piap.tabular import LimitImportBody

@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_deployment()
    yield


app = FastAPI(lifespan=lifespan, debug=False, title="PIAP Commercial Analytics", version="1.0.0", max_body_size=3 * 1024 * 1024, dependencies=[Depends(authorize_request)])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[host.strip() for host in settings.trusted_hosts.split(",")])
app.add_middleware(CORSMiddleware, allow_origins=origins(), allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"])
app.add_middleware(RequestIntegrity)
app.include_router(auth_router)
app.include_router(observability_router)
app.include_router(registration_router)
app.include_router(quarantine_router)
app.add_middleware(LimitImportBody)
app.include_router(operations_router)
app.include_router(commerce_router)
app.include_router(finance_router)
app.include_router(import_router)
app.include_router(reports_router)
app.include_router(intelligence_router)


@app.exception_handler(RequestValidationError)
async def invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
    details = [{"loc": issue["loc"], "msg": issue["msg"], "type": issue["type"]}
               for issue in error.errors()]
    return JSONResponse(status_code=422, content={"detail": details})


@app.exception_handler(DBAPIError)
@app.exception_handler(TimeoutError)
async def database_error(_: Request, error: DBAPIError | TimeoutError) -> JSONResponse:
    if not database_unavailable(error):
        raise error
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"}, headers={"Retry-After": "5"})


@app.get("/api/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health")
def health() -> dict[str, str]:
    with SessionLocal() as session:
        try:
            session.execute(text("SELECT 1 FROM public.auth_account_tokens LIMIT 0"))
            if settings.piap_env != "local":
                restricted = session.scalar(text(
                    "SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls "
                    "OR has_schema_privilege(current_user, 'public', 'CREATE') "
                    "OR has_table_privilege(current_user, 'public.audit_events', 'UPDATE,DELETE,TRUNCATE')) "
                    "FROM pg_roles WHERE rolname=current_user"
                ))
                if not restricted:
                    raise HTTPException(503, "Database runtime privileges are unrestricted")
            if settings.auth_email_mode == "smtp":
                session.execute(text("SELECT 1 FROM public.auth_mail_queue LIMIT 0"))
        except DBAPIError as error:
            if getattr(error.orig, "sqlstate", None) in ("42P01", "42501"):
                raise HTTPException(503, "Database schema or runtime grants are unavailable") from None
            raise
    return {"status": "ok"}


@app.get("/api/dashboard", response_model=Dashboard)
def get_dashboard(
    months: Literal["3", "6", "12"] = "12",
    market: Annotated[str | None, Query(min_length=1, max_length=16)] = None,
) -> Dashboard:
    with SessionLocal() as session, session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        if market is not None and session.scalar(select(Market.code).where(Market.code == market)) is None:
            raise HTTPException(404, "Unknown market")
        return dashboard(session, int(months), market)
