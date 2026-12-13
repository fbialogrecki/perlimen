from pydantic import field_validator

from perlimen_common.media_client import MediaConsumerSettings


class Settings(MediaConsumerSettings):
    service_name: str = "events"
    database_url: str = "sqlite+pysqlite:///:memory:"

    default_list_limit: int = 30
    max_list_limit: int = 100

    write_rate_limit_count: int = 60
    write_rate_limit_window_seconds: int = 60
    check_in_token_ttl_seconds: int = 300

    @field_validator("database_url")
    @classmethod
    def prefer_psycopg_driver(_cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value
