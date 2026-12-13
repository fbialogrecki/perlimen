"""Access to Users and Social through the monolith's domain adapters."""

from typing import Protocol, TypedDict, Unpack

from fastapi import Request

from events.domain.models import Event


class Notification(TypedDict):
    recipient_user_id: str
    actor_user_id: str | None
    event_type: str
    target_type: str
    target_id: str
    target_url: str
    title: str
    body: str | None
    dedupe_key: str
    metadata: dict[str, str | int | bool | None]


class EventOwner(Protocol):
    def check_page_role(self, page_id: str, user_id: str) -> str | None: ...

    def get_artist_ref(self, artist_id: str) -> dict[str, str] | None: ...

    def get_artist_refs(self, ids: list[str]) -> dict[str, dict[str, str]]: ...

    def get_active_user_refs(self, ids: list[str]) -> dict[str, dict[str, str]]: ...

    def get_user_by_username(self, username: str) -> dict[str, str] | None: ...

    def notify_user(self, **notice: Unpack[Notification]) -> bool: ...

    def announce_event(self, event: Event) -> bool: ...


def get_event_owner(request: Request) -> EventOwner:
    owner: EventOwner = request.app.state.event_owner
    return owner
