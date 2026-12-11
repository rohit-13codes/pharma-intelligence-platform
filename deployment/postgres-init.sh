#!/bin/sh
set -eu
export PIAP_OWNER_PASSWORD="$(cat /run/secrets/database_owner_password)"
export PIAP_RUNTIME_PASSWORD="$(cat /run/secrets/database_runtime_password)"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv owner_password PIAP_OWNER_PASSWORD
\getenv runtime_password PIAP_RUNTIME_PASSWORD
CREATE ROLE piap_owner LOGIN PASSWORD :'owner_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE piap_app_staging LOGIN PASSWORD :'runtime_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE piap_runtime_staging NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT piap_runtime_staging TO piap_app_staging;
ALTER DATABASE piap OWNER TO piap_owner;
REVOKE CONNECT, TEMPORARY ON DATABASE piap FROM PUBLIC;
GRANT CONNECT ON DATABASE piap TO piap_app_staging;
ALTER ROLE piap_app_staging IN DATABASE piap SET statement_timeout = '15s';
ALTER ROLE piap_app_staging IN DATABASE piap SET lock_timeout = '5s';
SQL
