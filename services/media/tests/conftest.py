from collections.abc import Generator

import pytest
from media.db.base import Base
from media.main_dependencies import settings
from services.media.tests.app import InMemoryObjectStorage, app
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(autouse=True)
def configure_test_settings() -> None:
    app.state.internal_token = "test-internal-token"
    settings.max_image_bytes = 10_000_000
    settings.max_upload_bytes = 10_100_000
    settings.upload_temp_dir = None


@pytest.fixture()
def object_storage() -> Generator[InMemoryObjectStorage]:
    storage = InMemoryObjectStorage()
    app.state.media_storage = storage
    try:
        yield storage
    finally:
        del app.state.media_storage


@pytest.fixture()
def session() -> Generator[Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.sessions = {"media": factory}
    db_session = factory()
    try:
        yield db_session
    finally:
        db_session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
