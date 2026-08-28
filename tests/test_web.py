"""The HTTP surface: uploads validated up front, failures reported as messages."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.server as server
from tests.conftest import FakeLLM


@pytest.fixture
def client(monkeypatch) -> TestClient:
    """A client whose analysis never reaches the network."""
    import app.pipeline as pipeline

    monkeypatch.setattr(pipeline, "AnthropicClient", lambda settings=None: FakeLLM())
    return TestClient(server.app)


def _wait(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = client.get(f"/jobs/{job_id}").json()
        if state["status"] in ("done", "error"):
            return state
        time.sleep(0.1)
    raise AssertionError("job did not finish")


# ----------------------------------------------------------------------
def test_health_does_not_call_the_api(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_index_serves_the_upload_page(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "TEN Capital Network" in response.text
    assert "Deck Analyzer" in response.text


def test_page_advertises_only_formats_the_api_accepts(client: TestClient):
    """A page offering a format the API rejects is a bug users find first."""
    from app.config import SUPPORTED_SUFFIXES

    text = client.get("/").text
    assert f'accept="{",".join(SUPPORTED_SUFFIXES)}"' in text
    assert ".docx" not in text


def test_page_states_the_real_upload_limit(client: TestClient):
    assert f"up to {server.MAX_UPLOAD_MB}&nbsp;MB" in client.get("/").text


def test_page_names_the_configured_notification_address(client: TestClient, monkeypatch):
    from app.config import EmailSettings

    monkeypatch.setattr(
        server,
        "EmailSettings",
        type(
            "S",
            (),
            {"from_env": staticmethod(
                lambda: EmailSettings(api_key="re_x", default_to="deals@example.com")
            )},
        ),
    )
    assert "deals@example.com" in client.get("/").text


def test_page_says_so_when_email_is_not_configured(client: TestClient, monkeypatch):
    from app.config import EmailSettings

    monkeypatch.setattr(
        server,
        "EmailSettings",
        type("S", (), {"from_env": staticmethod(lambda: EmailSettings(api_key=None))}),
    )
    text = client.get("/").text
    assert "Email delivery is not" in text


def test_page_warns_when_the_api_key_is_missing(client: TestClient, monkeypatch):
    from app.config import Settings

    monkeypatch.setattr(server, "_settings", lambda: Settings(api_key=None))
    assert "ANTHROPIC_API_KEY" in client.get("/").text


def test_rejects_an_unsupported_file_type(client: TestClient):
    response = client.post("/analyze", files={"deck": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_rejects_an_empty_upload(client: TestClient):
    response = client.post("/analyze", files={"deck": ("deck.pdf", b"", "application/pdf")})
    assert response.status_code == 400
    assert "empty" in response.json()["detail"]


def test_rejects_an_oversized_upload(client: TestClient, monkeypatch):
    monkeypatch.setattr(server, "MAX_UPLOAD_MB", 1)
    payload = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024)
    response = client.post("/analyze", files={"deck": ("big.pdf", payload, "application/pdf")})
    assert response.status_code == 413
    assert "upload limit" in response.json()["detail"]


def test_unknown_job_is_a_404(client: TestClient):
    assert client.get("/jobs/nope").status_code == 404
    assert client.get("/jobs/nope/pdf").status_code == 404


def test_full_run_produces_a_downloadable_pdf_and_json(client: TestClient, sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        response = client.post(
            "/analyze", files={"deck": ("sample_deck.pdf", handle, "application/pdf")}
        )
    assert response.status_code == 202
    job_id = response.json()["id"]

    state = _wait(client, job_id)
    assert state["status"] == "done", state["message"]
    assert state["company"]
    assert "of 30" in state["slots"]

    pdf = client.get(f"/jobs/{job_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    payload = client.get(f"/jobs/{job_id}/json")
    assert payload.status_code == 200
    assert "company_name" in payload.text


def test_an_unreadable_deck_becomes_an_error_status_not_a_crash(client: TestClient):
    response = client.post(
        "/analyze", files={"deck": ("broken.pdf", b"%PDF-1.4 not really", "application/pdf")}
    )
    assert response.status_code == 202
    state = _wait(client, response.json()["id"])
    assert state["status"] == "error"
    assert "Could not read the deck" in state["message"]


def test_downloads_are_refused_until_the_job_finishes(client: TestClient):
    job = server.Job(id="pending", filename="x.pdf")
    server._jobs[job.id] = job
    try:
        assert client.get(f"/jobs/{job.id}/pdf").status_code == 409
    finally:
        server._jobs.pop(job.id, None)


def test_missing_api_key_is_reported_before_any_upload_work(client: TestClient, monkeypatch):
    from app.config import Settings

    monkeypatch.setattr(server, "_settings", lambda: Settings(api_key=None))
    response = client.post("/analyze", files={"deck": ("deck.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]
