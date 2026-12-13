from types import SimpleNamespace

from events.api.routes import router
from fastapi import FastAPI

app = FastAPI()
app.include_router(router)

event_owner = SimpleNamespace(
    check_page_role=lambda page_id, user_id: "admin",
    get_artist_ref=lambda artist_id: None,
    get_artist_refs=lambda ids: {},
    get_active_user_refs=lambda ids: {},
    get_user_by_username=lambda username: None,
    notify_user=lambda **notice: False,
    announce_event=lambda event: False,
)
app.state.event_owner = event_owner
