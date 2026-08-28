"""Email the finished one-pager via Resend.

One HTTP call to ``POST https://api.resend.com/emails`` with the PDF attached.
No SDK: the request is a single well-understood POST, and owning it keeps the
failure modes explicit and the tests honest.

The governing rule is that **email never breaks a generation**. A missing key, a
bad address, an unverified domain, an outage or a timeout all produce an
:class:`EmailOutcome` describing what happened; nothing raises into the caller.
A one-pager that generated successfully must still be downloadable even if
nobody could be told about it.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence

from app.config import EmailSettings
from app.models.document import Document
from app.utils.logging import get_logger

log = get_logger("email")

RESEND_ENDPOINT = "https://api.resend.com/emails"

EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$")

# Resend caps a message at roughly 40MB total; stay well inside it.
MAX_ATTACHMENT_BYTES = 18 * 1024 * 1024


@dataclass
class EmailOutcome:
    """What happened. Never an exception."""

    sent: bool = False
    to: List[str] = field(default_factory=list)
    message_id: str = ""
    error: str = ""
    skipped: str = ""

    def summary(self) -> str:
        if self.sent:
            return f"Emailed to {', '.join(self.to)}"
        if self.skipped:
            return f"Email skipped: {self.skipped}"
        return f"Email failed: {self.error}"


def parse_recipients(raw: str) -> List[str]:
    """Split and validate a comma or semicolon separated recipient list."""
    candidates = [part.strip() for part in re.split(r"[,;]", raw or "") if part.strip()]
    return [c for c in candidates if EMAIL_RE.match(c)]


# ----------------------------------------------------------------------
# Message body
# ----------------------------------------------------------------------
def _money(value: Optional[float]) -> str:
    from app.output.pdf_generator import money

    return money(value)


def _summary_rows(document: Document) -> List[tuple]:
    total = len(document.fields())
    flagged = len(document.flagged_fields())
    return [
        ("Sector", (document.sector.value or "Not stated")),
        ("Stage", (document.stage.value or "Not stated")),
        ("Raise", _money(document.raise_amount_usd.value)),
        ("Pre-money", _money(document.pre_money_valuation_usd.value)),
        ("Committed", _money(document.amount_committed_usd.value)),
        ("Fields populated", f"{document.known_count()} of {total}"),
        ("Below 60% confidence", str(flagged)),
    ]


def build_subject(document: Document) -> str:
    name = document.display_name()
    stage = (document.stage.value or "").strip()
    return f"Deal summary: {name}" + (f" ({stage})" if stage else "")


def _list_block(title: str, items: Sequence[str]) -> str:
    if not items:
        return ""
    entries = "".join(f"<li style='margin:0 0 4px'>{html.escape(i)}</li>" for i in items)
    return (
        f"<p style='margin:18px 0 6px;font:600 11px/1.4 Arial,sans-serif;"
        f"letter-spacing:.06em;color:#1F4E79'>{html.escape(title.upper())}</p>"
        f"<ul style='margin:0;padding-left:18px;font:13px/1.5 Arial,sans-serif;color:#111820'>"
        f"{entries}</ul>"
    )


def build_html(document: Document, disclaimer: str) -> str:
    rows = "".join(
        f"<tr>"
        f"<td style='padding:5px 12px 5px 0;color:#5C6673;font:12px/1.4 Arial,sans-serif;"
        f"white-space:nowrap'>{html.escape(label)}</td>"
        f"<td style='padding:5px 0;color:#111820;font:600 13px/1.4 Arial,sans-serif'>"
        f"{html.escape(value)}</td></tr>"
        for label, value in _summary_rows(document)
    )

    tagline = (document.tagline.value or "").strip()
    provenance = document.provenance
    notes = list(provenance.ingest_warnings) + list(provenance.truncations)

    return f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#F6F8FA">
<div style="max-width:640px;margin:0 auto;background:#fff;border:1px solid #C9D1DA;
            border-radius:10px;padding:26px 28px">
  <h1 style="margin:0 0 2px;font:700 21px/1.25 Arial,sans-serif;color:#111820">
    {html.escape(document.display_name())}</h1>
  <p style="margin:0 0 18px;font:13px/1.45 Arial,sans-serif;color:#5C6673">
    {html.escape(tagline) if tagline else "One-page investor deal summary"}</p>

  <table style="border-collapse:collapse;width:100%">{rows}</table>

  {_list_block("Strengths", document.key_strengths.value or [])}
  {_list_block("Risks", document.key_risks.value or [])}
  {_list_block("Request from founder", document.missing_information.value or [])}

  <p style="margin:22px 0 0;padding-top:14px;border-top:1px solid #C9D1DA;
            font:11px/1.5 Arial,sans-serif;color:#5C6673">
    The one-page summary is attached as a PDF.<br>
    Source: {html.escape(provenance.source_filename or "uploaded deck")}
    &middot; {provenance.source_page_count} slides
    &middot; {html.escape(provenance.model)}
    &middot; est. ${provenance.estimated_cost_usd:.3f}<br>
    {("<br>".join(html.escape(n) for n in notes) + "<br>") if notes else ""}
    {html.escape(disclaimer)}
  </p>
</div>
</body></html>"""


def build_text(document: Document, disclaimer: str) -> str:
    lines = [document.display_name(), "=" * len(document.display_name()), ""]
    for label, value in _summary_rows(document):
        lines.append(f"{label + ':':24}{value}")

    for title, items in (
        ("Strengths", document.key_strengths.value or []),
        ("Risks", document.key_risks.value or []),
        ("Request from founder", document.missing_information.value or []),
    ):
        if items:
            lines += ["", title.upper()] + [f"  - {i}" for i in items]

    provenance = document.provenance
    lines += [
        "",
        "The one-page summary is attached as a PDF.",
        f"Source: {provenance.source_filename} ({provenance.source_page_count} slides), "
        f"{provenance.model}, est. ${provenance.estimated_cost_usd:.3f}",
    ]
    lines += list(provenance.ingest_warnings) + list(provenance.truncations)
    lines += ["", disclaimer]
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Sending
# ----------------------------------------------------------------------
def _attachment(path: Path) -> Optional[dict]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        log.warning("could not attach %s: %s", path, exc)
        return None
    if len(data) > MAX_ATTACHMENT_BYTES:
        log.warning("attachment %s is too large to email (%.1f MB)", path.name, len(data) / 1e6)
        return None
    return {"filename": path.name, "content": base64.b64encode(data).decode("ascii")}


def send_result_email(
    document: Document,
    pdf_path: str | Path,
    to: str = "",
    config: Optional[EmailSettings] = None,
    disclaimer: str = (
        "Generated from the supplied deck only. Fields the deck does not state are "
        "left blank rather than estimated."
    ),
    extra_attachments: Sequence[str | Path] = (),
) -> EmailOutcome:
    """Send the finished summary. Returns what happened; never raises."""
    config = config or EmailSettings.from_env()

    if not config.enabled:
        return EmailOutcome(skipped="email disabled")
    if not config.available:
        return EmailOutcome(skipped="no RESEND_API_KEY configured")

    recipients = parse_recipients(to or config.default_to)
    if not recipients:
        raw = (to or config.default_to).strip()
        return EmailOutcome(
            skipped="no valid recipient"
            if not raw
            else f"'{raw}' is not a valid email address"
        )

    attachments = []
    pdf = _attachment(Path(pdf_path))
    if pdf:
        attachments.append(pdf)
    for extra in extra_attachments:
        blob = _attachment(Path(extra))
        if blob:
            attachments.append(blob)

    payload = {
        "from": config.from_addr,
        "to": recipients,
        "subject": build_subject(document),
        "html": build_html(document, disclaimer),
        "text": build_text(document, disclaimer),
    }
    if attachments:
        payload["attachments"] = attachments
    if config.reply_to:
        payload["reply_to"] = config.reply_to

    try:
        import httpx

        response = httpx.post(
            RESEND_ENDPOINT,
            json=payload,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout,
        )
    except ImportError:  # pragma: no cover - dependency missing
        return EmailOutcome(error="httpx is not installed; run pip install httpx")
    except Exception as exc:  # noqa: BLE001 - a network failure must not escape
        log.warning("Resend request failed: %s", exc)
        return EmailOutcome(to=recipients, error=f"could not reach Resend ({exc})")

    if response.status_code >= 400:
        detail = _error_detail(response)
        log.warning("Resend rejected the message (%s): %s", response.status_code, detail)
        return EmailOutcome(to=recipients, error=_explain(response.status_code, detail, config))

    message_id = ""
    try:
        message_id = str(response.json().get("id", ""))
    except Exception:  # pragma: no cover - non-JSON success body
        pass

    log.info("emailed %s to %s", document.display_name(), ", ".join(recipients))
    return EmailOutcome(sent=True, to=recipients, message_id=message_id)


def _explain(status: int, detail: str, config: EmailSettings) -> str:
    """Turn a Resend rejection into something the reader can act on.

    The unverified-domain 403 is by far the most common failure: until a domain
    is verified, Resend's shared sender delivers only to the account owner, so
    any other recipient looks like a broken integration.
    """
    lowered = detail.lower()
    if status == 403 and ("verify a domain" in lowered or "own email address" in lowered):
        return (
            "Resend will only deliver to the account owner until a sending domain is "
            "verified. Verify the domain at resend.com/domains, then set RESEND_FROM to "
            f"an address on it (currently {config.from_addr}). Resend said: {detail}"
        )
    if status == 401:
        return f"Resend rejected the API key. Check RESEND_API_KEY. Resend said: {detail}"
    if status == 422:
        return f"Resend could not accept the message. Resend said: {detail}"
    if status == 429:
        return f"Resend rate limit reached. Resend said: {detail}"
    return f"Resend returned {status}: {detail}"


def _error_detail(response) -> str:
    try:
        body = response.json()
    except Exception:  # pragma: no cover - non-JSON error body
        return response.text[:200]
    return str(body.get("message") or body.get("error") or body)[:300]
