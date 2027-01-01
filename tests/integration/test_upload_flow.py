import hashlib
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

import httpx
from reportlab.pdfgen import canvas
from sqlalchemy import text
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.config import get_settings
from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedRow,
    ExtractedSection,
)
from custody_report_service.repositories import idempotency as idempotency_repo
from custody_report_service.repositories import jobs as jobs_repo
from custody_report_service.services import deliveries as deliveries_service
from custody_report_service.services import holdings as holdings_service
from custody_report_service.services import uploads as uploads_service

CITI_CSV = (
    b"Security ID,Value Date,Qty,Unit Price,CCY\n"
    b'US0378331005,30/11/2026,"1.500,00","101,25",USD\n'
)
MIXED_CSV = (
    b"Security ID,Value Date,Qty,Unit Price,CCY\n"
    b'US0378331005,30/11/2026,"1.500,00","101,25",USD\n'
    b'US0378331006,30/11/2026,"10,00","5,00",USD\n'
    b'US5949181045,30/11/2026,"20,00",abc,USD\n'
)

TWO_ROWS_CSV = (
    b"Security ID,Value Date,Qty,Unit Price,CCY\n"
    b'US0378331005,30/11/2026,"1.500,00","101,25",USD\n'
    b'US5949181045,30/11/2026,"20,00","410,50",USD\n'
)

BNY_CSV = b"isin_code,as_of,shares,px,ccy\nUS0378331005,20261130,1500,101.25,USD\n"

CITI_ID = 2  # Migration seed order: Pershing=1, Citi=2, BNY=3

HOOK_URL = "https://client.example/hook"
HOOK_SECRET = "not-a-real-webhook-secret"


def upload_and_wait(client, content, custodian="Citi", filename="f.csv"):
    response = upload(client, content, custodian, filename)
    assert response.status_code in (200, 202)
    job = client.get(response.headers["Location"]).json()
    assert job["status"] == "done", job
    return response, job


def upload(client, content, custodian="Citi", filename="f.csv"):
    return client.post(
        "/documents",
        params={"custodian": custodian},
        files={"file": (filename, content, "text/csv")},
    )


def test_upload_then_list(client):
    response, job = upload_and_wait(client, CITI_CSV, filename="citi.csv")

    assert response.status_code == 202
    assert job["result"]["rows_loaded"] == 1

    page = client.get("/holdings").json()
    assert page["total"] == 1
    assert page["items"][0]["isin"] == "US0378331005"
    assert Decimal(page["items"][0]["quantity"]) == Decimal("1500")


def test_reupload_same_custodian_returns_same_document(client):
    first, first_job = upload_and_wait(client, CITI_CSV, filename="citi.csv")
    second, second_job = upload_and_wait(client, CITI_CSV, filename="citi_copy.csv")

    assert second.status_code == 200
    assert second_job["id"] == first_job["id"]


def test_reupload_other_custodian_returns_409(client):
    client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("citi.csv", CITI_CSV, "text/csv")},
    )
    response = client.post(
        "/documents",
        params={"custodian": "BNY"},
        files={"file": ("citi.csv", CITI_CSV, "text/csv")},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_conflict"


def test_upload_with_bad_rows_reports_line_numbers(client):
    response, job = upload_and_wait(client, MIXED_CSV, filename="mixed.csv")

    result = job["result"]
    assert result["rows_loaded"] == 1
    assert result["rows_skipped"] == 2
    assert [s["line"] for s in result["skipped"]] == [3, 4]


def test_unknown_currency_skips_only_that_row(client):
    content = CITI_CSV + b'US5949181045,30/11/2026,"20,00","410,50",JPY\n'

    _, job = upload_and_wait(client, content)

    result = job["result"]
    assert result["rows_loaded"] == 1
    assert result["skipped"] == [{"line": 3, "reason": "unknown currency: 'JPY'"}]


def test_same_rows_in_a_different_file_do_not_duplicate_holdings(client):
    upload_and_wait(client, CITI_CSV, filename="a.csv")
    second, second_job = upload_and_wait(client, CITI_CSV + b"\n", filename="b.csv")

    assert second.status_code == 202
    assert client.get("/holdings").json()["total"] == 1


def test_get_single_holding(client):
    upload(client, CITI_CSV)

    response = client.get(f"/holdings/{CITI_ID}/US0378331005/2026-11-30")

    assert response.status_code == 200
    assert response.json()["custodian"] == "Citi"


def test_get_missing_holding_returns_404(client):
    response = client.get(f"/holdings/{CITI_ID}/US0378331005/2026-11-30")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "holding_not_found"


def test_pagination_returns_total_and_one_page(client):
    upload(client, TWO_ROWS_CSV)

    page = client.get("/holdings", params={"limit": 1, "offset": 1}).json()

    assert page["total"] == 2
    assert len(page["items"]) == 1


def test_empty_file_returns_422(client):
    response = upload(client, b"")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_file_format"


def test_wrong_layout_returns_422_with_missing_columns(client):
    response = upload(client, BNY_CSV, custodian="Citi")

    assert response.status_code == 422
    assert "missing columns" in response.json()["error"]["message"]


def test_bom_prefixed_file_is_accepted(client):
    response, job = upload_and_wait(client, b"\xef\xbb\xbf" + CITI_CSV)

    assert job["result"]["rows_loaded"] == 1


def test_concurrent_upload_of_same_file_returns_existing_job(client, monkeypatch):
    _, first_job = upload_and_wait(client, CITI_CSV, filename="citi.csv")
    real_lookup = jobs_repo.get_job_by_sha256
    calls = []

    def lookup_misses_once(session, sha256):
        calls.append(sha256)
        if len(calls) == 1:
            return None
        return real_lookup(session, sha256)

    monkeypatch.setattr(jobs_repo, "get_job_by_sha256", lookup_misses_once)

    response = upload(client, CITI_CSV, filename="citi_again.csv")

    assert response.status_code == 200
    assert response.json()["job_id"] == first_job["id"]
    assert len(calls) == 2


def test_worker_that_lost_its_lease_discards_its_results(client, monkeypatch):
    monkeypatch.setattr(jobs_repo, "complete_job", lambda *args, **kwargs: False)

    response = upload(client, CITI_CSV, filename="citi.csv")
    job = client.get(response.headers["Location"]).json()

    assert job["status"] == "processing"
    assert job["document_id"] is None
    assert client.get("/holdings").json()["total"] == 0


def make_storage_flaky(monkeypatch, failures):
    real_get = storage.get_object
    calls = []

    def flaky_get(key):
        calls.append(key)
        if len(calls) <= failures:
            raise ConnectionError("storage unavailable")
        return real_get(key)

    monkeypatch.setattr(storage, "get_object", flaky_get)


def test_transient_failure_schedules_a_retry(client, monkeypatch):
    make_storage_flaky(monkeypatch, failures=1)

    response = upload(client, CITI_CSV, filename="citi.csv")
    job = client.get(response.headers["Location"]).json()

    assert job["status"] == "pending"
    assert job["error"] == "internal error"
    assert client.get("/holdings").json()["total"] == 0


def test_last_attempt_moves_job_to_failed(client, monkeypatch):
    monkeypatch.setattr(uploads_service, "MAX_ATTEMPTS", 1)
    make_storage_flaky(monkeypatch, failures=1)

    response = upload(client, CITI_CSV, filename="citi.csv")
    job = client.get(response.headers["Location"]).json()

    assert job["status"] == "failed"


def test_sweep_retries_a_due_job(client, connection, monkeypatch):
    make_storage_flaky(monkeypatch, failures=1)
    response = upload(client, CITI_CSV, filename="citi.csv")
    connection.execute(text("UPDATE jobs SET run_after = now() - interval '1 second'"))

    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        swept = uploads_service.sweep_stuck_jobs(s)

    job = client.get(response.headers["Location"]).json()
    assert swept == 1
    assert job["status"] == "done"
    assert job["result"]["rows_loaded"] == 1


def post_csv(client, content, filename="a.csv", headers=None):
    return client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": (filename, content, "text/csv")},
        headers=headers,
    )


def test_same_idempotency_key_replays_the_first_response(client):
    headers = {"Idempotency-Key": "upload-1"}
    first = post_csv(client, CITI_CSV, headers=headers)
    second = post_csv(client, CITI_CSV, headers=headers)

    assert second.status_code == 202
    assert second.json() == first.json()


def test_reusing_a_key_for_a_different_file_returns_422(client):
    headers = {"Idempotency-Key": "upload-1"}
    post_csv(client, CITI_CSV, headers=headers)
    response = post_csv(client, TWO_ROWS_CSV, filename="b.csv", headers=headers)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "idempotency_key_mismatch"


def test_key_still_in_progress_returns_409(client, connection):
    api_key_id = connection.execute(text("SELECT id FROM api_keys")).scalar_one()
    file_hash = hashlib.sha256(CITI_CSV).hexdigest()
    request_hash = hashlib.sha256(f"Citi:{file_hash}".encode()).hexdigest()
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        idempotency_repo.claim_key(s, api_key_id, "upload-1", request_hash)
        s.commit()

    response = post_csv(client, CITI_CSV, headers={"Idempotency-Key": "upload-1"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "idempotency_key_in_use"


def test_another_key_uploading_the_same_file_shares_the_job(client, issue_key):
    other = {"Authorization": f"Bearer {issue_key(['documents:write'])}"}
    first = post_csv(client, CITI_CSV)
    second = post_csv(client, CITI_CSV, headers=other)

    assert second.json()["job_id"] == first.json()["job_id"]
    assert client.get(second.headers["Location"], headers=other).status_code == 200


def test_another_key_cannot_read_a_job_it_did_not_upload(client, issue_key):
    other = {"Authorization": f"Bearer {issue_key(['documents:write'])}"}
    response = post_csv(client, CITI_CSV)

    assert client.get(response.headers["Location"], headers=other).status_code == 404


def capture_webhooks(connection, monkeypatch):
    connection.execute(
        text("UPDATE api_keys SET webhook_url = :url, webhook_secret = :secret"),
        {"url": HOOK_URL, "secret": HOOK_SECRET},
    )
    sent = []

    def fake_send(url, secret, payload):
        sent.append((url, secret, payload))
        return True

    monkeypatch.setattr(deliveries_service.webhooks, "send_webhook", fake_send)
    return sent


def test_done_job_sends_a_webhook(client, connection, monkeypatch):
    sent = capture_webhooks(connection, monkeypatch)
    _, job = upload_and_wait(client, CITI_CSV, filename="hook.csv")

    assert sent == []  # the worker only records; it never sends
    deliver(connection)

    assert sent == [
        (HOOK_URL, HOOK_SECRET, {"job_id": job["id"], "status": "done", "error": None})
    ]


def test_retry_does_not_send_a_webhook(client, connection, monkeypatch):
    sent = capture_webhooks(connection, monkeypatch)
    make_storage_flaky(monkeypatch, failures=1)

    upload(client, CITI_CSV, filename="hook.csv")
    deliver(connection)

    assert sent == []


def test_final_failure_sends_a_webhook_with_a_safe_error(
    client, connection, monkeypatch
):
    sent = capture_webhooks(connection, monkeypatch)
    monkeypatch.setattr(uploads_service, "MAX_ATTEMPTS", 1)
    make_storage_flaky(monkeypatch, failures=1)

    response = upload(client, CITI_CSV, filename="hook.csv")
    job_id = response.json()["job_id"]
    deliver(connection)

    assert sent == [
        (
            HOOK_URL,
            HOOK_SECRET,
            {"job_id": job_id, "status": "failed", "error": "internal error"},
        )
    ]


def test_one_failing_webhook_does_not_stop_the_others(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)
    connection.execute(
        text(
            "INSERT INTO api_keys (name, key_hash, scopes, webhook_url, webhook_secret)"
            "VALUES ('second', :hash, ARRAY['documents:write'], :url, :secret)"
        ),
        {"hash": "b" * 64, "url": "https://second.example/hook", "secret": HOOK_SECRET},
    )
    response = upload(client, CITI_CSV, filename="isolate.csv")
    job_id = response.json()["job_id"]
    connection.execute(
        text(
            "INSERT INTO job_access (job_id, api_key_id) "
            "SELECT :job, id FROM api_keys ON CONFLICT DO NOTHING"
        ),
        {"job": job_id},
    )
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        uploads_service.deliveries_repo.record_deliveries(
            s, job_id, {"job_id": job_id, "status": "done", "error": None}
        )
        s.commit()
    calls = []

    def flaky_send(url, secret, payload):
        calls.append(url)
        if url == HOOK_URL:
            raise httpx.InvalidURL("broken")
        return True

    monkeypatch.setattr(deliveries_service.webhooks, "send_webhook", flaky_send)

    assert deliver(connection) == 2
    assert sorted(calls) == sorted([HOOK_URL, "https://second.example/hook"])


def find_deliveries(connection):
    return connection.execute(
        text("SELECT job_id, status, payload FROM webhook_deliveries")
    ).all()


def test_done_job_records_a_delivery(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)

    _, job = upload_and_wait(client, CITI_CSV, filename="outbox.csv")

    rows = find_deliveries(connection)
    assert len(rows) == 1
    assert rows[0].job_id == job["id"]
    assert rows[0].status == "pending"
    assert rows[0].payload["status"] == "done"


def test_stale_worker_records_no_delivery(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)
    monkeypatch.setattr(uploads_service, "MAX_ATTEMPTS", 1)
    make_storage_flaky(monkeypatch, failures=1)
    monkeypatch.setattr(jobs_repo, "fail_job", lambda *args, **kwargs: False)

    upload(client, CITI_CSV, filename="stale_outbox.csv")

    assert find_deliveries(connection) == []


def test_job_is_not_done_if_recording_fails(client, connection, monkeypatch):
    def broken_record(session, job_id, payload):
        raise RuntimeError("cannot record")

    monkeypatch.setattr(
        uploads_service.deliveries_repo, "record_deliveries", broken_record
    )

    response = upload(client, CITI_CSV, filename="atomic.csv")
    job = client.get(response.headers["Location"]).json()

    assert job["status"] == "pending"
    assert client.get("/holdings").json()["total"] == 0


def claim(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        rows = uploads_service.deliveries_repo.claim_deliveries(s, 60, 10)
        s.commit()
    return rows


def test_claimed_delivery_is_not_claimed_again(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)
    upload_and_wait(client, CITI_CSV, filename="claim.csv")

    first = claim(connection)
    second = claim(connection)

    assert len(first) == 1
    assert first[0]["attempts"] == 1
    assert second == []


def deliver(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        return deliveries_service.deliver_due(s)


def test_deliverer_marks_a_sent_delivery(client, connection, monkeypatch):
    sent = capture_webhooks(connection, monkeypatch)
    upload_and_wait(client, CITI_CSV, filename="deliver.csv")

    handled = deliver(connection)

    assert handled == 1
    assert len(sent) == 1
    assert find_deliveries(connection)[0].status == "delivered"


def test_deliverer_retries_a_failed_send(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)
    upload_and_wait(client, CITI_CSV, filename="retry.csv")
    monkeypatch.setattr(
        deliveries_service.webhooks, "send_webhook", lambda *args: False
    )

    deliver(connection)

    assert find_deliveries(connection)[0].status == "pending"


def test_deliverer_does_not_send_to_a_revoked_key(client, connection, monkeypatch):
    sent = capture_webhooks(connection, monkeypatch)
    upload_and_wait(client, CITI_CSV, filename="revoked.csv")
    connection.execute(text("UPDATE api_keys SET revoked_at = now()"))

    deliver(connection)

    assert sent == []
    assert find_deliveries(connection)[0].status == "failed"


def test_key_revoked_during_a_round_is_not_sent_to(client, connection, monkeypatch):
    capture_webhooks(connection, monkeypatch)
    connection.execute(
        text(
            "INSERT INTO api_keys (name, key_hash, scopes, webhook_url, webhook_secret)"
            "VALUES ('second', :hash, ARRAY['documents:write'], :url, :secret)"
        ),
        {"hash": "c" * 64, "url": "https://second.example/hook", "secret": HOOK_SECRET},
    )
    response = upload(client, CITI_CSV, filename="revoke-mid.csv")
    job_id = response.json()["job_id"]
    connection.execute(
        text(
            "INSERT INTO job_access (job_id, api_key_id) "
            "SELECT :job, id FROM api_keys ON CONFLICT DO NOTHING"
        ),
        {"job": job_id},
    )
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        uploads_service.deliveries_repo.record_deliveries(s, job_id, {"job_id": job_id})
        s.commit()
    calls = []

    def revoke_second_key_while_sending(url, secret, payload):
        calls.append(url)
        connection.execute(
            text("UPDATE api_keys SET revoked_at = now() WHERE name = 'second'")
        )
        return True

    monkeypatch.setattr(
        deliveries_service.webhooks, "send_webhook", revoke_second_key_while_sending
    )

    assert deliver(connection) == 2
    assert calls == [HOOK_URL]


def test_upload_invalidates_cached_list(client):
    assert client.get("/holdings").json()["total"] == 0

    upload_and_wait(client, CITI_CSV, filename="citi.csv")

    assert client.get("/holdings").json()["total"] == 1


def test_repeated_list_is_served_from_cache(client, monkeypatch):
    first = client.get("/holdings").json()

    def fail(*args):
        raise AssertionError("should not query the database")

    monkeypatch.setattr(holdings_service, "get_holdings_page", fail)

    assert client.get("/holdings").json() == first


def test_too_many_requests_get_429(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_capacity", 2)

    assert client.get("/holdings").status_code == 200
    assert client.get("/holdings").status_code == 200
    response = client.get("/holdings")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "1"
    assert response.json()["error"]["code"] == "rate_limited"


def make_pdf(text="BNY 2026-11-30 US0378331005 1500 101.25 USD"):
    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(100, 700, text)
    page.save()
    return buffer.getvalue()


def upload_pdf(client, content):
    return client.post(
        "/documents", files={"file": ("report.pdf", content, "application/pdf")}
    )


def make_section(custodian, price="101.25", total="151875.00"):
    row = ExtractedRow(
        isin="US0378331005",
        quantity="1500",
        price=price,
        currency="USD",
        value="151875.00",
    )
    return ExtractedSection(
        custodian=custodian, valuation_date="2026-11-30", total=total, rows=[row]
    )


def test_pdf_upload_loads_the_extracted_rows(client, extractor):
    extractor.report = ExtractedReport(
        sections=[
            make_section("BNY"),
            make_section("Citi", price=None),
            make_section("Nobody"),
        ]
    )

    response = upload_pdf(client, make_pdf())

    assert response.status_code == 202
    job = client.get(response.headers["Location"]).json()
    assert job["status"] == "done"
    assert job["result"]["rows_loaded"] == 1
    assert job["result"]["rows_skipped"] == 2
    assert client.get("/holdings").json()["items"][0]["custodian"] == "BNY"


def test_no_transaction_is_open_while_the_model_is_called(
    client, connection, monkeypatch
):
    queued = []
    queue = SimpleNamespace(enqueue=lambda path, job_id: queued.append(job_id))
    monkeypatch.setattr(uploads_service, "get_queue", lambda: queue)
    upload_pdf(client, make_pdf())
    seen = []

    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:

        class Probe:
            def extract(self, text):
                seen.append(session.in_transaction())
                return ExtractedReport(sections=[])

        uploads_service.process_upload(session, queued[0], Probe())

    assert seen == [False]


def test_rejected_model_answer_is_not_logged(client, extractor, monkeypatch, caplog):
    answer = '{"sections": "PRIVATE"}'
    monkeypatch.setattr(
        extractor, "extract", lambda text: ExtractedReport.model_validate_json(answer)
    )

    response = upload_pdf(client, make_pdf())

    job = client.get(response.headers["Location"]).json()
    assert job["status"] == "pending"
    assert "ValidationError" in caplog.text
    assert "PRIVATE" not in caplog.text


def test_tiny_price_skips_only_that_row(client):
    content = CITI_CSV + b'US5949181045,30/11/2026,"20,00","0,0000001",USD\n'

    _, job = upload_and_wait(client, content)

    result = job["result"]
    assert result["rows_loaded"] == 1
    assert [s["line"] for s in result["skipped"]] == [3]


def test_section_with_a_missing_row_waits_for_review(client, extractor, connection):
    extractor.report = ExtractedReport(
        sections=[make_section("BNY"), make_section("Citi", total="999999.00")]
    )

    response = upload_pdf(client, make_pdf())

    job = client.get(response.headers["Location"]).json()
    assert job["status"] == "done"
    assert job["result"]["rows_loaded"] == 1
    item = connection.execute(text("SELECT * FROM review_items")).one()
    assert item.custodian == "Citi"
    assert item.reason == "rows do not add up to the printed total"
    assert item.rows[0]["price"] == "101.25"


def hold_citi(client, extractor):
    """Upload a report whose Citi section does not add up."""
    extractor.report = ExtractedReport(sections=[make_section("Citi", total="1.00")])
    return upload_pdf(client, make_pdf()).json()["job_id"]


def test_reviewer_sees_what_is_waiting(client, extractor):
    job_id = hold_citi(client, extractor)

    response = client.get("/reviews")

    assert response.status_code == 200
    [item] = response.json()
    assert item["job_id"] == job_id
    assert item["custodian"] == "Citi"
    assert item["rows"][0]["isin"] == "US0378331005"


def test_another_key_cannot_see_my_reviews(client, extractor, issue_key):
    hold_citi(client, extractor)
    other = {"Authorization": f"Bearer {issue_key(['documents:write'])}"}

    assert client.get("/reviews", headers=other).json() == []


def approve(client, price="101.25", value="151875.00"):
    [item] = client.get("/reviews").json()
    row = {
        "isin": "US0378331005",
        "quantity": "1500",
        "price": price,
        "currency": "USD",
        "value": value,
    }
    body = {"custodian": "Citi", "valuation_date": "2026-11-30", "rows": [row]}
    return item["id"], client.post(f"/reviews/{item['id']}/approve", json=body)


def test_approved_rows_are_loaded(client, extractor):
    hold_citi(client, extractor)

    _, response = approve(client)

    assert response.status_code == 200
    assert response.json() == {"rows_loaded": 1}
    assert client.get("/holdings").json()["total"] == 1
    assert client.get("/reviews").json() == []


def test_a_mistyped_price_is_refused_and_keeps_waiting(client, extractor):
    hold_citi(client, extractor)

    _, response = approve(client, price="110.25")

    assert response.status_code == 422
    assert "row 1: quantity x price" in response.json()["error"]["message"]
    assert client.get("/holdings").json()["total"] == 0
    assert len(client.get("/reviews").json()) == 1


def test_an_item_is_approved_only_once(client, extractor):
    hold_citi(client, extractor)
    item_id, _ = approve(client)

    again = client.post(f"/reviews/{item_id}/reject")

    assert again.status_code == 404


def test_rejected_rows_are_not_loaded(client, extractor):
    hold_citi(client, extractor)
    [item] = client.get("/reviews").json()

    response = client.post(f"/reviews/{item['id']}/reject")

    assert response.status_code == 204
    assert client.get("/holdings").json()["total"] == 0
    assert client.get("/reviews").json() == []


def test_another_key_cannot_reject_my_review(client, extractor, issue_key):
    hold_citi(client, extractor)
    [item] = client.get("/reviews").json()
    other = {"Authorization": f"Bearer {issue_key(['documents:write'])}"}

    response = client.post(f"/reviews/{item['id']}/reject", headers=other)

    assert response.status_code == 404
    assert len(client.get("/reviews").json()) == 1


def test_job_result_says_how_many_reviews_are_waiting(client, extractor):
    job_id = hold_citi(client, extractor)

    assert client.get(f"/jobs/{job_id}").json()["result"]["reviews_pending"] == 1

    approve(client)

    assert client.get(f"/jobs/{job_id}").json()["result"]["reviews_pending"] == 0


def test_approval_refreshes_the_cached_holdings_list(client, extractor):
    hold_citi(client, extractor)
    assert client.get("/holdings").json()["total"] == 0

    approve(client)

    assert client.get("/holdings").json()["total"] == 1


def test_an_absurd_value_is_refused_not_a_crash(client, extractor):
    hold_citi(client, extractor)

    _, response = approve(client, value="1e1000000")

    assert response.status_code == 422
    assert len(client.get("/reviews").json()) == 1
