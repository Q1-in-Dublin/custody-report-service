from decimal import Decimal

CITI_CSV = (
    b"Security ID,Value Date,Qty,Unit Price,CCY\n"
    b'US0378331005,30/11/2026,"1.500,00","101,25",USD\n'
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
