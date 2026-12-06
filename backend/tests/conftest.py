import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.dependencies import auth_rate_limit
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.db.session import engine
from app.main import app


@pytest.fixture
def db_session():
    settings = get_settings()
    if settings.environment.lower() != "development":
        pytest.fail("Database model tests are restricted to the development environment.")
    if engine.dialect.name != "postgresql":
        pytest.fail("Database model tests require PostgreSQL with PostGIS; SQLite is not supported.")

    with engine.connect() as connection:
        transaction = connection.begin()
        if not inspect(connection).has_table("users"):
            transaction.rollback()
            pytest.fail("Database schema is not migrated; run `alembic upgrade head` first.")
        session = Session(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            session.close()
            if transaction.is_active:
                transaction.rollback()


@pytest.fixture
def client(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[auth_rate_limit] = lambda: None
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
