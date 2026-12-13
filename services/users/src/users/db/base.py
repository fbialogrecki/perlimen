from collections.abc import Iterable

from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


def lock_user_write_domains(session: Session, user_ids: Iterable[str]) -> None:
    if session.get_bind().dialect.name == "postgresql":
        for user_id in sorted(set(user_ids)):
            session.execute(
                text("select pg_advisory_xact_lock(hashtextextended(:user_id, 1431520594))"),
                {"user_id": user_id},
            )
