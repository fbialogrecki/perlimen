from fastapi import FastAPI
from social.api.routes import router

app = FastAPI()
app.include_router(router)


class FakeSocialOwner:
    def __init__(self) -> None:
        self.blocked: set[tuple[str, str]] = set()

    def blocks(self, viewer_id: str) -> tuple[set[str], set[str]]:
        return (
            {b for a, b in self.blocked if a == viewer_id},
            {a for a, b in self.blocked if b == viewer_id},
        )

    def followed_users(self, viewer_id: str) -> set[str]:
        return set()

    def mention(self, kind: str, handle: str) -> dict[str, str] | None:
        if kind == "profile" and handle == "nightcrawler":
            return {
                "target_type": "user",
                "target_id": "user-1",
                "handle": handle,
                "display_name": "Night Crawler",
                "target_url": "/u/nightcrawler",
                "recipient_user_id": "user-1",
            }
        return None

    def notify(self, payload: dict[str, object]) -> None:
        pass
