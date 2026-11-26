#!/bin/sh
set -eu
python -m app.database.wait_for_db
python -m app.integrations.minio_storage ensure
alembic upgrade head
python -m app.database.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
