from custody_report_service.webhooks import serialize, sign, verify

SECRET = "not-a-real-secret"


def test_serialize_ignores_key_order():
    a = serialize({"status": "done", "job_id": 7})
    b = serialize({"job_id": 7, "status": "done"})
    assert a == b


def test_verify_accepts_a_valid_signature():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify(SECRET, 1798054380, body, signature) is True


def test_verify_rejects_a_changed_body():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    tampered = serialize({"job_id": 7, "status": "processing"})
    assert verify(SECRET, 1798054380, tampered, signature) is False


def test_verify_rejects_a_different_timestamp():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify(SECRET, 1798054381, body, signature) is False


def test_verify_rejects_a_wrong_secret():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify("not-a-real-other-secret", 1798054380, body, signature) is False
