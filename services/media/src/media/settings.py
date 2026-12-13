from pydantic import field_validator

from perlimen_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "media"
    database_url: str = "sqlite+pysqlite:///:memory:"

    max_image_bytes: int = 10_000_000
    # Includes bounded multipart framing while preserving the 10 MB image limit.
    max_upload_bytes: int = 10_100_000
    upload_temp_dir: str | None = None
    allowed_image_content_types: tuple[str, ...] = ("image/jpeg", "image/png", "image/webp")
    allowed_asset_contexts: tuple[str, ...] = (
        "user_avatar",
        "page_avatar",
        "post_image",
        "event_poster",
    )

    @field_validator("database_url")
    @classmethod
    def prefer_psycopg_driver(_cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value
