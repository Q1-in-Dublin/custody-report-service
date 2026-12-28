import os

from pydantic import SecretStr
from sqlalchemy import text

from custody_report_service import database


class FakeSettings:
    database_url = SecretStr(os.environ.get("TEST_DATABASE_URL", ""))


def test_a_dropped_connection_is_replaced(engine, monkeypatch):
    monkeypatch.setattr(database, "get_settings", lambda: FakeSettings)
    database.get_engine.cache_clear()
    app_engine = database.get_engine()
    try:
        with app_engine.connect() as conn:
            pid = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()

        with engine.connect() as admin:
            admin.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})

        with app_engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        app_engine.dispose()
        database.get_engine.cache_clear()
