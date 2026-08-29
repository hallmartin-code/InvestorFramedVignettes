"""Email delivery: useful when it works, and never fatal when it does not."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

import app.notifications.emailer as emailer
from app.config import EmailSettings
from app.models.analysis import Analysis
from app.notifications.emailer import (
    build_html,
    build_subject,
    build_text,
    parse_recipients,
    send_result_email,
)
from tests.conftest import FakeLLM


@pytest.fixture
def document(deck) -> Analysis:
    """A full analysis from the fake model - the same shape the emailer ships."""
    from app.analysis.analyzer import analyze

    analysis = analyze(deck, FakeLLM())
    analysis.provenance.source_filename = "Testco_deck.pdf"
    analysis.provenance.source_page_count = 4
    analysis.provenance.model = "claude-opus-5"
    analysis.provenance.estimated_cost_usd = 0.25
    return analysis


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "Testco_onepager.pdf"
    path.write_bytes(b"%PDF-1.4\nfake\n")
    return path


@pytest.fixture
def config() -> EmailSettings:
    return EmailSettings(
        api_key="re_test", from_addr="TEN <a@b.com>", default_to="Info@tencapital.group"
    )


class FakeResponse:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code = status_code
        self._body = body if body is not None else {"id": "msg_123"}
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


@pytest.fixture
def captured(monkeypatch):
    """Capture the outgoing request instead of sending it."""
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent["url"] = url
        sent["payload"] = json
        sent["headers"] = headers
        return FakeResponse()

    import httpx

    monkeypatch.setattr(httpx, "post", fake_post)
    return sent


# ----------------------------------------------------------------------
# Recipients
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Info@tencapital.group", ["Info@tencapital.group"]),
        ("a@b.com, c@d.org", ["a@b.com", "c@d.org"]),
        ("a@b.com; c@d.org", ["a@b.com", "c@d.org"]),
        ("not-an-email", []),
        ("", []),
        ("a@b.com, broken", ["a@b.com"]),
    ],
)
def test_recipient_parsing(raw, expected):
    assert parse_recipients(raw) == expected


# ----------------------------------------------------------------------
# Message content
# ----------------------------------------------------------------------
def test_subject_names_the_company_and_the_frame_count(document: Analysis):
    subject = build_subject(document)
    assert "Testco" in subject
    assert str(len(document.vignettes)) in subject


def test_body_carries_every_vignette(document: Analysis):
    html = build_html(document, "disclaimer")
    for vignette in document.vignettes:
        assert vignette.title in html
        assert vignette.closing_ic_question in html
        assert vignette.red_flag in html
    assert "Investor-framed Vignettes" in html


def test_body_carries_all_eight_parts_in_plain_text(document: Analysis):
    text = build_text(document, "disclaimer")
    for vignette in document.vignettes:
        assert vignette.title.upper() in text
        assert vignette.investment_thesis in text
        assert vignette.return_model in text
        assert vignette.gating_milestone in text
        assert vignette.red_flag in text
        assert vignette.closing_ic_question in text


def test_evidence_rows_reach_the_email(document: Analysis):
    text = build_text(document, "d")
    for row in document.vignettes[0].deck_cited_evidence:
        assert row.element in text
        assert row.evidence in text


def test_body_reports_provenance(document: Analysis):
    text = build_text(document, "disclaimer")
    assert "Testco_deck.pdf" in text
    assert "claude-opus-5" in text
    assert "disclaimer" in text


def test_body_reports_the_dimensions_covered(document: Analysis):
    text = build_text(document, "d")
    assert "Frames span" in text


def test_html_escapes_content(document: Analysis):
    document.vignettes[0].closing_ic_question = "<script>alert(1)</script>"
    html = build_html(document, "d")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


# ----------------------------------------------------------------------
# Sending
# ----------------------------------------------------------------------
def test_sends_to_the_configured_address(document, pdf, config, captured):
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is True
    assert outcome.to == ["Info@tencapital.group"]
    assert outcome.message_id == "msg_123"
    assert captured["url"] == emailer.RESEND_ENDPOINT
    assert captured["headers"]["Authorization"] == "Bearer re_test"


def test_attaches_the_pdf(document, pdf, config, captured):
    send_result_email(document, pdf, config=config)
    attachments = captured["payload"]["attachments"]
    assert len(attachments) == 1
    assert attachments[0]["filename"] == "Testco_onepager.pdf"
    assert base64.b64decode(attachments[0]["content"]).startswith(b"%PDF")


def test_can_also_attach_the_json(document, pdf, config, captured, tmp_path):
    extra = tmp_path / "Testco_onepager.json"
    extra.write_text(json.dumps({"company_name": {"value": "Testco"}}), encoding="utf-8")
    send_result_email(document, pdf, config=config, extra_attachments=[extra])
    names = [a["filename"] for a in captured["payload"]["attachments"]]
    assert names == ["Testco_onepager.pdf", "Testco_onepager.json"]


def test_explicit_recipient_overrides_the_default(document, pdf, config, captured):
    outcome = send_result_email(document, pdf, to="someone@else.com", config=config)
    assert outcome.to == ["someone@else.com"]
    assert captured["payload"]["to"] == ["someone@else.com"]


def test_oversized_attachment_is_dropped_not_fatal(document, pdf, config, captured, monkeypatch):
    monkeypatch.setattr(emailer, "MAX_ATTACHMENT_BYTES", 4)
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is True
    assert "attachments" not in captured["payload"]


# ----------------------------------------------------------------------
# Failure is always reported, never raised
# ----------------------------------------------------------------------
def test_no_api_key_is_skipped_quietly(document, pdf):
    outcome = send_result_email(document, pdf, config=EmailSettings(api_key=None))
    assert outcome.sent is False
    assert "RESEND_API_KEY" in outcome.skipped


def test_disabled_is_skipped(document, pdf, config):
    config.enabled = False
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is False
    assert outcome.skipped == "email disabled"


def test_invalid_recipient_is_reported(document, pdf, config):
    config.default_to = "not-an-address"
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is False
    assert "not a valid email address" in outcome.skipped


def test_network_failure_is_caught(document, pdf, config, monkeypatch):
    import httpx

    def boom(*a, **k):
        raise httpx.ConnectError("no route to host")

    monkeypatch.setattr(httpx, "post", boom)
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is False
    assert "could not reach Resend" in outcome.error


def test_unverified_domain_403_explains_the_fix(document, pdf, config, monkeypatch):
    import httpx

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **k: FakeResponse(403, {"message": "You can only send to your own email address"}),
    )
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is False
    assert "resend.com/domains" in outcome.error


def test_bad_key_401_is_explained(document, pdf, config, monkeypatch):
    import httpx

    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResponse(401, {"message": "invalid"}))
    outcome = send_result_email(document, pdf, config=config)
    assert "RESEND_API_KEY" in outcome.error


def test_non_json_error_body_is_survivable(document, pdf, config, monkeypatch):
    import httpx

    monkeypatch.setattr(
        httpx, "post", lambda *a, **k: FakeResponse(500, None, text="upstream exploded")
    )
    outcome = send_result_email(document, pdf, config=config)
    assert outcome.sent is False
    assert "500" in outcome.error


# ----------------------------------------------------------------------
# Pipeline integration
# ----------------------------------------------------------------------
def test_a_failed_email_does_not_fail_the_generation(sample_pdf, tmp_path, monkeypatch):
    """The artefacts exist before the email is attempted; delivery cannot undo them."""
    import app.pipeline as pipeline
    import httpx

    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResponse(500, {"message": "down"}))
    result = pipeline.run(
        sample_pdf,
        tmp_path,
        client=FakeLLM(),
        email_settings=EmailSettings(api_key="re_test", default_to="Info@tencapital.group"),
    )
    assert result.doc_path.exists()
    assert result.json_path.exists()
    assert result.email.sent is False
    assert "500" in result.email.error


def test_pipeline_sends_by_default(sample_pdf, tmp_path, captured):
    import app.pipeline as pipeline

    from tests.conftest import FakeLLM

    result = pipeline.run(
        sample_pdf,
        tmp_path,
        client=FakeLLM(),
        email_settings=EmailSettings(api_key="re_test", default_to="Info@tencapital.group"),
    )
    assert result.email.sent is True
    assert captured["payload"]["to"] == ["Info@tencapital.group"]


def test_pipeline_can_suppress_email(sample_pdf, tmp_path):
    import app.pipeline as pipeline

    from tests.conftest import FakeLLM

    result = pipeline.run(sample_pdf, tmp_path, client=FakeLLM(), send_email=False)
    assert result.email.sent is False
    assert result.email.skipped == "disabled for this run"
