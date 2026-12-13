from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from events.api.security import reset_write_quota_for_tests
from events.db.base import Base
from events.domain.models import Event
from events.main_dependencies import settings
from services.events.tests.app import app
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

PAGE_ID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture(autouse=True)
def configure_test_settings() -> None:
    app.state.internal_token = "test-internal-token"
    settings.write_rate_limit_count = 60
    settings.write_rate_limit_window_seconds = 60
    reset_write_quota_for_tests()


@pytest.fixture()
def session() -> Generator[Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.sessions = {"events": factory}
    db_session = factory()
    db_session.add(
        Event(
            slug="warehouse-signal",
            title="Warehouse Signal",
            starts_at=datetime(2026, 7, 1, 22, 0, tzinfo=UTC),
            city="Warsaw",
            page_id=PAGE_ID,
            created_by_user_id="user-1",
            genres=["techno"],
        )
    )
    db_session.commit()
    try:
        yield db_session
    finally:
        db_session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
