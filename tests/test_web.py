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
    assert "Investor-Framed Vignettes" in response.text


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
    assert client.get("/jobs/nope/docx").status_code == 404


def test_full_run_produces_a_downloadable_docx_and_json(client: TestClient, sample_pdf: Path):
    with sample_pdf.open("rb") as handle:
        response = client.post(
            "/analyze", files={"deck": ("sample_deck.pdf", handle, "application/pdf")}
        )
    assert response.status_code == 202
    job_id = response.json()["id"]

    state = _wait(client, job_id)
    assert state["status"] == "done", state["message"]
    assert state["company"]
    assert state["slots"] == "5 vignettes"
    assert len(state["archetypes"]) == 5

    docx = client.get(f"/jobs/{job_id}/docx")
    assert docx.status_code == 200
    assert "wordprocessingml" in docx.headers["content-type"]
    assert docx.content.startswith(b"PK")  # a .docx is a zip container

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
        assert client.get(f"/jobs/{job.id}/docx").status_code == 409
    finally:
        server._jobs.pop(job.id, None)


def test_missing_api_key_is_reported_before_any_upload_work(client: TestClient, monkeypatch):
    from app.config import Settings

    monkeypatch.setattr(server, "_settings", lambda: Settings(api_key=None))
    response = client.post("/analyze", files={"deck": ("deck.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


# ----------------------------------------------------------------------
# Branding assets
# ----------------------------------------------------------------------
def test_favicon_is_served_at_the_root_path(client: TestClient):
    """Browsers ask for /favicon.ico directly, whatever the link tags say."""
    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/x-icon"
    assert response.content[:4] == b"\x00\x00\x01\x00"  # ICO magic


@pytest.mark.parametrize(
    "path,content_type",
    [
        ("/static/favicon.svg", "image/svg+xml"),
        ("/static/favicon.ico", "image/x-icon"),
        ("/static/favicon.png", "image/png"),
        ("/static/favicon-16x16.png", "image/png"),
        ("/static/favicon-32x32.png", "image/png"),
        ("/static/favicon-192x192.png", "image/png"),
        ("/static/favicon-512x512.png", "image/png"),
        ("/static/apple-touch-icon.png", "image/png"),
    ],
)
def test_icon_assets_are_reachable(client: TestClient, path, content_type):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)
    assert len(response.content) > 200


@pytest.mark.parametrize("size", [16, 32, 192, 512])
def test_png_icons_are_the_size_they_claim(size):
    """A link tag advertising 32x32 must not point at some other resolution."""
    from PIL import Image

    with Image.open(Path("web/static") / f"favicon-{size}x{size}.png") as image:
        assert image.size == (size, size)
        assert image.mode in ("RGBA", "LA", "P")  # transparent for light and dark tabs


def test_page_links_every_icon_it_ships(client: TestClient):
    text = client.get("/").text
    assert 'type="image/png" sizes="32x32" href="/static/favicon-32x32.png"' in text
    assert 'type="image/png" sizes="16x16" href="/static/favicon-16x16.png"' in text
    assert 'type="image/svg+xml" href="/static/favicon.svg"' in text
    assert 'rel="apple-touch-icon" href="/static/apple-touch-icon.png"' in text
    assert 'name="theme-color"' in text


def test_every_linked_icon_actually_exists(client: TestClient):
    """Nothing in the head may 404 - a broken icon link is invisible until shipped."""
    import re

    text = client.get("/").text
    hrefs = re.findall(r'<link rel="(?:icon|apple-touch-icon)"[^>]*href="([^"]+)"', text)
    assert hrefs, "no icon links found"
    for href in hrefs:
        assert client.get(href).status_code == 200, f"{href} is linked but not served"


def test_static_assets_survive_the_railway_ignore_rules():
    """`*.png` in .railwayignore would otherwise strip the touch icon on deploy."""
    rules = Path(".railwayignore").read_text(encoding="utf-8")
    assert "!web/static/**" in rules


def test_the_icons_are_derived_from_the_committed_brand_artwork():
    """Every icon must come from the supplied mark, not a redrawing of it.

    An earlier version drew the mark from geometry because the artwork was not
    available; its teal was 59 off the official value. This asserts the icons
    really do carry the artwork's colours.
    """
    from PIL import Image

    source = Path("app/assets/ten_capital_mark.png")
    assert source.is_file(), "the brand artwork must be committed"

    def dominant(path, count=3):
        with Image.open(path) as image:
            pixels = [p for p in image.convert("RGBA").get_flattened_data() if p[3] > 200]
        from collections import Counter

        # Quantise slightly so resampling noise does not split a colour.
        rounded = Counter((p[0] // 12, p[1] // 12, p[2] // 12) for p in pixels)
        return {c for c, _ in rounded.most_common(count)}

    assert dominant(source) & dominant("web/static/favicon-192x192.png"), (
        "the generated icon does not share the artwork's dominant colours"
    )


def test_the_svg_favicon_carries_the_same_mark():
    """The SVG wraps the artwork, so it cannot drift from the PNGs in shape."""
    svg = Path("web/static/favicon.svg").read_text(encoding="utf-8")
    assert "data:image/png;base64," in svg
    assert 'viewBox="0 0 100 100"' in svg
