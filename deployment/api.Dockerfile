FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/backend
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/piap backend/piap
COPY backend/migrations backend/migrations
COPY backend/alembic.ini backend/alembic.ini
COPY deployment/runtime-grants.sql deployment/runtime-grants.sql
COPY scripts/migrate.py scripts/backup_restore.py scripts/verify_runtime.py scripts/
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "piap.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
