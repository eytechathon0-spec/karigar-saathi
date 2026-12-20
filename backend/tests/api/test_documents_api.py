from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")
pytest.importorskip("multipart")

from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.documents.reader import DocumentReader
from app.documents.service import DocumentService
from app.main import create_app
from tests.document_images import png_bytes
from tests.unit.test_documents_service import BILL_TEXT, FakeOcr


def make_client(tmp_path, text: str = BILL_TEXT) -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        rate_limit_per_minute=1000,
    )

    def factory(conversations):
        return DocumentService(
            conversations, FakeOcr(text), DocumentReader(conversations.rulebook, lambda: date(2026, 12, 20))
        )

    return TestClient(create_app(settings, documents=factory))


def upload(client: TestClient, session_id: str, data: bytes, content_type: str = "image/png", **form):
    return client.post(
        f"/api/sessions/{session_id}/documents", files={"file": ("bill.png", data, content_type)}, data=form
    )


def test_status(tmp_path) -> None:
    with make_client(tmp_path) as client:
        body = client.get("/api/documents/status").json()
    assert body["available"] is True and body["languages"] == ["eng", "hin"]
    assert "application/pdf" in body["accepted"]


def test_upload_apply_and_remove(tmp_path) -> None:
    with make_client(tmp_path) as client:
        session = client.post("/api/sessions").json()
        assert session["checklist"]["items"][0]["id"] == "PAN"
        response = upload(client, session["id"], png_bytes(["x"]), document_type="utility_bill")
        assert response.status_code == 200
        document = response.json()["document"]
        assert document["document_type"] == "utility_bill" and document["stored"] is False
        applied = client.post(
            f"/api/sessions/{session['id']}/documents/{document['id']}/apply", json={"facts": ["state"]}
        )
        assert applied.status_code == 200
        assert applied.json()["turn"]["kind"] == "document"
        removed = client.delete(f"/api/sessions/{session['id']}/documents/{document['id']}")
        assert removed.status_code == 200 and removed.json()["documents"] == []


def test_bad_file_is_rejected(tmp_path) -> None:
    with make_client(tmp_path) as client:
        session = client.post("/api/sessions").json()
        response = upload(client, session["id"], b"not an image", "text/plain")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "document_bad_format"


def test_unknown_document_id(tmp_path) -> None:
    with make_client(tmp_path) as client:
        session = client.post("/api/sessions").json()
        response = client.post(f"/api/sessions/{session['id']}/documents/abcdefgh/apply", json={})
    assert response.status_code == 404


def test_readiness_pack_json_and_pdf(tmp_path) -> None:
    with make_client(tmp_path) as client:
        session = client.post("/api/sessions").json()
        pack = client.get(f"/api/sessions/{session['id']}/report")
        pdf = client.get(f"/api/sessions/{session['id']}/report.pdf")
    assert pack.status_code == 200
    assert pack.json()["draft_notice"].startswith("DRAFT ONLY")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    assert "attachment" in pdf.headers["content-disposition"]
