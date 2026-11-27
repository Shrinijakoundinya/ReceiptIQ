# ReceiptIQ — Production Deployment & Operations Guide

## 1. Environment Separation (Development vs. Production)

ReceiptIQ enforces strict configuration invariants in `app/core/config.py`:

| Setting | Development Default | Production Requirement (`ENVIRONMENT=production`) |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | Must be `production`. |
| `DEBUG` | `true` | Must be `false` (startup fails if `true`; interactive `/docs`, `/redoc`, and `/openapi.json` are disabled). |
| `SECRET_KEY` | Insecure dev placeholder | Must be a cryptographically random string of $\ge 32$ characters (startup fails if default or $<32$ chars). |
| `POSTGRES_PASSWORD` | `receiptiq_secret` | Must be replaced with a non-default database password (startup fails if default). |
| `Cookie Secure Flag` | `secure=False` | Automatically switches to `secure=True` (`HttpOnly`, `SameSite=Lax`). |

Generate a production `SECRET_KEY`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## 2. Controlled Docker Deployment

### Development Stack
```bash
cp .env.example .env
docker compose up -d --build
```

### Controlled Production Stack
`docker-compose.prod.yml` binds PostgreSQL strictly to `127.0.0.1`, requires explicit `SECRET_KEY` and `POSTGRES_PASSWORD` variables, runs `alembic upgrade head` prior to starting multi-worker `uvicorn`, and runs the backend container as non-root user `appuser` (UID `10001`):

```bash
export POSTGRES_USER=receiptiq
export POSTGRES_PASSWORD="<strong-production-db-password>"
export POSTGRES_DB=receiptiq_db
export SECRET_KEY="<48-byte-random-secret-key>"

docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

---

## 3. Database Migrations (Alembic)

Check current schema revision:
```bash
docker exec receiptiq-backend alembic current
```
Expected head revision: `0004_review_and_expenses (head)`.

Apply pending migrations manually:
```bash
docker exec receiptiq-backend alembic upgrade head
```

---

## 4. Persistent Storage & Backup / Restore Procedures

ReceiptIQ persists state across two named Docker volumes:
1. **`receiptiq_postgres_data`** (`/var/lib/postgresql/data`): Relational tables, extraction JSONB records, versioned corrections, and immutable audit logs.
2. **`receiptiq_receipt_storage`** (`/app/storage/receipts`): Uploaded physical JPEG, PNG, and PDF documents stored under `<receipt_uuid>/<file_uuid>.<ext>`.

### PostgreSQL Backup & Restore
Create a consistent compressed database dump:
```bash
docker exec receiptiq-db pg_dump -U receiptiq -d receiptiq_db -F c > receiptiq_backup_$(date +%Y%m%d).dump
```

Restore from a database dump:
```bash
cat receiptiq_backup_YYYYMMDD.dump | docker exec -i receiptiq-db pg_restore -U receiptiq -d receiptiq_db --clean --if-exists
```

### Physical Receipt File Volume Backup
```bash
docker run --rm -v receiptiq_receipt_storage:/source:ro -v $(pwd):/backup alpine \
  tar -czf /backup/receipt_files_$(date +%Y%m%d).tar.gz -C /source .
```

---

## 5. Health & Readiness Probes

- **Liveness Probe (`GET /api/v1/health`)**: Returns HTTP `200 OK` with `"status": "healthy"` or `"degraded"` and `"database": "connected"`.
- **Readiness Probe (`GET /api/v1/ready`)**: Returns HTTP `200 OK` when PostgreSQL responds to `SELECT 1` within 1 second, or HTTP `503 Service Unavailable` if the database is unreachable. Used by Docker Compose `healthcheck`.
- **Graceful Shutdown**: FastAPI `lifespan` context manager in `app/main.py` cleanly disposes `async_engine` connections on `SIGTERM`.
