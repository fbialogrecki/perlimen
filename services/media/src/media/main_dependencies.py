from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session, sessionmaker

from media.settings import Settings
from media.storage import ObjectStorage

settings = Settings()


def get_session(request: Request) -> Generator[Session]:
    factory: sessionmaker[Session] = request.app.state.sessions["media"]
    with factory() as session:
        yield session


def get_object_storage(request: Request) -> ObjectStorage:
    storage: ObjectStorage = request.app.state.media_storage
    return storage


def get_upload_storage(
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> ObjectStorage:
    if not storage.ready():
        raise HTTPException(status_code=503, detail="private media directory is not ready")
    return storage
