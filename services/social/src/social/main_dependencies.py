from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from social.settings import Settings

settings = Settings()


def get_db_session(request: Request) -> Generator[Session]:
    factory: sessionmaker[Session] = request.app.state.sessions["social"]
    with factory() as session:
        yield session
