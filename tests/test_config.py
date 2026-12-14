from custody_report_service.config import Settings

# Test PW
DB_PASSWORD = "db-pass-123"
STORAGE_SECRET = "storage-secret-456"


def make_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"postgresql://postgres:{DB_PASSWORD}localhost:5432/docpipeline",
        storage_endpoint="http://localhost:9000",
        storage_access_key="minio",
        storage_secret_key=STORAGE_SECRET,
    )


def test_secrets_are_hidden_when_printed():
    text = str(make_settings())

    assert DB_PASSWORD not in text
    assert STORAGE_SECRET not in text


def test_secrets_can_be_read_explicitly():
    settings = make_settings()

    assert settings.storage_secret_key.get_secret_value() == STORAGE_SECRET
