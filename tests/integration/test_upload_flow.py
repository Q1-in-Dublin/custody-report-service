from decimal import Decimal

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

CITI_ID = 2  # 마이그레이션 seed 순서: Pershing=1, Citi=2, BNY=3


def upload(client, content, custodian="Citi", filename="f.csv"):
    return client.post(
        "/documents",
        params={"custodian": custodian},
        files={"file": (filename, content, "text/csv")},
    )


def test_upload_then_list(client):
    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("citi.csv", CITI_CSV, "text/csv")},
    )
    assert response.status_code == 201
    assert response.json()["rows_loaded"] == 1

    page = client.get("/holdings").json()
    assert page["total"] == 1
    assert page["items"][0]["isin"] == "US0378331005"
    assert Decimal(page["items"][0]["quantity"]) == Decimal("1500")


def test_reupload_same_custodian_returns_same_document(client):
    first = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("citi.csv", CITI_CSV, "text/csv")},
    )
    second = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("citi_copy.csv", CITI_CSV, "text/csv")},
    )
    assert second.status_code == 200
    assert second.json()["document_id"] == first.json()["document_id"]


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
    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("mixed.csv", MIXED_CSV, "text/csv")},
    )

    body = response.json()
    assert response.status_code == 201
    assert body["rows_loaded"] == 1
    assert body["rows_skipped"] == 2
    assert [s["line"] for s in body["skipped"]] == [3, 4]


def test_same_rows_in_a_different_file_do_not_duplicate_holdings(client):
    client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("a.csv", CITI_CSV, "text/csv")},
    )
    second = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("b.csv", CITI_CSV + b"\n", "text/csv")},
    )

    assert second.status_code == 201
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
    response = upload(client, b"\xef\xbb\xbf" + CITI_CSV)

    assert response.status_code == 201
    assert response.json()["rows_loaded"] == 1
