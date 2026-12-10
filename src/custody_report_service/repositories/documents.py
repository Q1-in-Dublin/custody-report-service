import json

from sqlalchemy import text
from sqlalchemy.orm import Session

GET_BY_SHA256 = text("""
    SELECT id, sha256, filename, storage_key, size_bytes,
           rows_loaded, rows_skipped, skipped, uploaded_at, custodian
    FROM documents
    WHERE sha256 = :sha256
""")

INSERT_DOCUMENT = text("""
    INSERT INTO documents
        (sha256, filename, storage_key, size_bytes,
         rows_loaded, rows_skipped, skipped, custodian)
    VALUES
        (:sha256, :filename, :storage_key, :size_bytes,
         :rows_loaded, :rows_skipped, CAST(:skipped AS JSONB), :custodian)
    RETURNING id
""")


def get_by_sha256(session: Session, sha256: str) -> dict | None:
    row = session.execute(GET_BY_SHA256, {"sha256": sha256}).mappings().first()
    return dict(row) if row else None


def insert_document(session: Session, doc: dict) -> int:
    params = {**doc, "skipped": json.dumps(doc["skipped"])}
    return session.execute(INSERT_DOCUMENT, params).scalar_one()
