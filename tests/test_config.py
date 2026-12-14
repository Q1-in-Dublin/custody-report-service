from sqlalchemy.engine import URL

from custody_report_service.config import Settings

# Test PW
DB_PASSWORD = "not-a-real-password"
STORAGE_SECRET = "not-a-real-secret"

DB_URL = URL.create(
    "postgresql",
    username="postgres",
    password=DB_PASSWORD,
    host="localhost",
    port=5432,
    database="docpipeline",
).render_as_string(hide_password=False)


def make_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url=DB_URL,
        storage_endpoint="http://localhost:9000",
        storage_access_key="minio",
        storage_secret_key=STORAGE_SECRET,
        redis_url="redis://localhost:6379/0",
    )


def test_secrets_are_hidden_when_printed():
    text = str(make_settings())

    assert DB_PASSWORD not in text
    assert STORAGE_SECRET not in text


def test_secrets_can_be_read_explicitly():
    settings = make_settings()

    assert settings.storage_secret_key.get_secret_value() == STORAGE_SECRET
    assert DB_PASSWORD in settings.database_url.get_secret_value()
