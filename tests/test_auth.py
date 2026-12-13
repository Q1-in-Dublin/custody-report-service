from custody_report_service.auth import generate_api_key, hash_api_key


def test_generated_key_has_prefix():
    key = generate_api_key()
    assert key.startswith("crs_")


def test_generated_keys_are_unique():
    keys = {generate_api_key() for _ in range(100)}
    assert len(keys) == 100


def test_hash_is_deterministic():
    assert hash_api_key("crs_abc") == hash_api_key("crs_abc")


def test_hash_is_64_hex_chars():
    h = hash_api_key("crs_abc")
    assert len(h) == 64
    assert all(c in "0123456789abcdef" for c in h)


def test_hash_differs_from_raw_key():
    assert hash_api_key("crs_abc") != "crs_abc"
