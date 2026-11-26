import os

url = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://crm:crm_dev_password@localhost:5432/photography_crm",
)
database_name = url.rsplit("/", 1)[-1]
if not database_name.startswith("crm_test"):
    os.environ["DATABASE_URL"] = url.rsplit("/", 1)[0] + "/crm_test"
os.environ["APP_ENV"] = "test"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["DEBUG"] = "false"
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("MINIO_ROOT_USER", os.environ.get("MINIO_ROOT_USER", "crm_minio"))
os.environ.setdefault("MINIO_ROOT_PASSWORD", os.environ.get("MINIO_ROOT_PASSWORD", "crm_minio_dev_password"))
os.environ.setdefault("MINIO_BUCKET", "photos")

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, engine
from app.services.rbac_sync import sync_rbac


def _ensure_test_database() -> None:
    test_url = os.environ["DATABASE_URL"]
    admin_url = test_url.rsplit("/", 1)[0] + "/postgres"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    name = test_url.rsplit("/", 1)[-1]
    with admin.connect() as connection:
        exists = connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    if not os.environ["DATABASE_URL"].rsplit("/", 1)[-1].startswith("crm_test"):
        raise RuntimeError("Тесты можно запускать только на базе crm_test")
    _ensure_test_database()
    command.upgrade(Config("alembic.ini"), "head")
    _truncate()
    yield
    _truncate()


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    _truncate()


def _truncate() -> None:
    with engine.begin() as connection:
        connection.execute(text("SET synchronous_commit TO OFF"))
        names = connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
        ).scalars().all()
        if not names:
            return
        connection.execute(text("SET session_replication_role = 'replica'"))
        for name in names:
            connection.execute(text(f'DELETE FROM "{name}"'))
        connection.execute(text("SET session_replication_role = 'origin'"))


@pytest.fixture
def db() -> Session:
    session = SessionLocal()
    try:
        sync_rbac(session)
        session.commit()
        yield session
    finally:
        session.close()
