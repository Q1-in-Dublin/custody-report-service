from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from custody_report_service.config import get_settings


@lru_cache
def get_engine() -> Engine:
    url = (
        get_settings()
        .database_url.get_secret_value()
        .replace("postgresql://", "postgresql+psycopg://", 1)
    )
    # Failed statements are logged, and must not carry the client's data.
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
