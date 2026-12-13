from pydantic import field_validator

from perlimen_common.media_client import MediaConsumerSettings


class Settings(MediaConsumerSettings):
    service_name: str = "social"
    database_url: str = "sqlite+pysqlite:///:memory:"

    default_feed_limit: int = 30
    max_feed_limit: int = 100
    max_post_body_length: int = 2000
    max_comment_body_length: int = 1000
    write_rate_limit_count: int = 60
    write_rate_limit_window_seconds: int = 60

    @field_validator("database_url")
    @classmethod
    def prefer_psycopg_driver(_cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value
