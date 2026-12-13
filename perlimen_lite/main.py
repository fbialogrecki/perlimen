"""Perlimen API with independent sessions for each schema."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.script import ScriptDirectory
from events.api.routes import erase_account_data as erase_events_account
from events.api.routes import router as events_router
from events.api.schemas import AccountErasureRequest as EventsErasureRequest
from events.owner import EventOwner
from fastapi import Depends, FastAPI, HTTPException
from media.api.routes import erase_account_data as erase_media_account
from media.api.routes import router as media_router
from media.api.schemas import AccountErasureRequest as MediaErasureRequest
from pydantic import BaseModel, ConfigDict, Field
from social.api.routes import anonymize_author
from social.api.routes import router as social_router
from social.api.schemas import AnonymizeAuthorRequest
from social.owner import SocialOwner
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from users.account_erasure import ErasureStages, account_erasure_worker
from users.api.routes import (
    SessionAuthenticationError,
    session_authentication_error,
)
from users.api.routes import (
    router as users_router,
)

from events import main_dependencies as events
from media import main_dependencies as media
from perlimen_common.api_security import require_internal_token
from perlimen_common.health import ok
from perlimen_lite.database import DOMAINS, endpoint, engine_for, migration_config, required, role
from perlimen_lite.events import MonolithEventOwner
from perlimen_lite.media_access import local_asset_lookup, media_access_router
from perlimen_lite.media_storage import LocalMediaStorage
from perlimen_lite.smtp import validate_smtp
from perlimen_lite.social import MonolithSocialOwner
from social import main_dependencies as social
from users import main_dependencies as users

SERVICE = "perlimen-lite"
MODULES = {
    "users": users_router,
    "social": social_router,
    "events": events_router,
    "media": media_router,
}


class OperatorIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1)
    email: str | None = None
    username: str | None = None


def create_app() -> FastAPI:
    url = endpoint()
    internal_token = required("THRESHOLD_INTERNAL_TOKEN")
    media_root = Path(required("PERLIMEN_LITE_MEDIA_ROOT")).absolute()
    storage = LocalMediaStorage(media_root)
    engines = {domain: engine_for(url, domain, "runtime") for domain in DOMAINS}
    factories = {
        d: sessionmaker(bind=engine, expire_on_commit=False) for d, engine in engines.items()
    }
    heads = {d: set(ScriptDirectory.from_config(migration_config(d)).get_heads()) for d in DOMAINS}

    lookup = local_asset_lookup(factories["media"])
    for consumer in (users.settings, social.settings, events.settings):
        consumer.use_local_media(lookup)
    media.settings.upload_temp_dir = str(media_root)
    validate_smtp(users.settings)

    social_owner: SocialOwner = MonolithSocialOwner(factories["users"], factories["events"])

    def erase_social(user_id: str) -> None:
        with factories["social"]() as session:
            anonymize_author(AnonymizeAuthorRequest(user_id=user_id), session)

    def erase_events(user_id: str, artist_profile_ids: list[str]) -> None:
        with factories["events"]() as session:
            erase_events_account(
                EventsErasureRequest(user_id=user_id, artist_profile_ids=artist_profile_ids),
                session,
            )

    def erase_media(user_id: str) -> None:
        with factories["media"]() as session:
            erase_media_account(MediaErasureRequest(user_id=user_id), session, storage)

    stages = ErasureStages(social=erase_social, events=erase_events, media=erase_media)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop = asyncio.Event()
        try:
            async with asyncio.TaskGroup() as tasks:
                if users.settings.account_erasure_worker_enabled:
                    tasks.create_task(
                        account_erasure_worker(
                            factories["users"], users.settings, stop, stages=stages
                        )
                    )
                try:
                    yield
                finally:
                    stop.set()
        finally:
            for engine in engines.values():
                engine.dispose()

    app = FastAPI(title="Perlimen", lifespan=lifespan)
    app.add_exception_handler(SessionAuthenticationError, session_authentication_error)
    app.state.social_owner = social_owner
    event_owner: EventOwner = MonolithEventOwner(factories["users"], factories["social"])
    app.state.event_owner = event_owner

    app.state.internal_token = internal_token
    app.state.sessions = factories
    # Erasure resolves the adapter without I/O so it can commit the fence first.
    app.state.media_storage = storage
    app.include_router(
        media_access_router(factories, storage),
        prefix="/media",
        dependencies=[Depends(require_internal_token)],
    )
    for domain, router in MODULES.items():
        app.include_router(
            router, prefix=f"/{domain}", dependencies=[Depends(require_internal_token)]
        )

    @app.post(
        "/users/internal/v1/operator-identity", dependencies=[Depends(require_internal_token)]
    )
    def confirm_operator_identity(identity: OperatorIdentity) -> OperatorIdentity:
        # The gateway verified the bearer. Do not resolve or link a product account here.
        return identity

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return ok(SERVICE)

    @app.get("/readyz")
    def readyz() -> dict[str, str]:
        if not storage.ready():
            raise HTTPException(status_code=503, detail="private media directory is not ready")
        for domain, engine in engines.items():
            try:
                with engine.connect() as conn:
                    namespace, login = conn.exec_driver_sql(
                        "SELECT current_schema, current_user"
                    ).one()
                    revisions = set(
                        conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
                    )
            except SQLAlchemyError:
                raise HTTPException(status_code=503, detail="database is not ready") from None
            if (namespace, login) != (domain, role(domain, "runtime")) or revisions != heads[
                domain
            ]:
                raise HTTPException(status_code=503, detail="database is not ready")
        return ok(SERVICE)

    return app


app = create_app()
