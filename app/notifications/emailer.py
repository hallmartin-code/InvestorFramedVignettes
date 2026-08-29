"""Email the finished vignette one-pager via Resend.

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
from app.models.analysis import Analysis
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
CONFIDENCE_COLOUR = {"high": "#1F7A4D", "medium": "#B0771B", "low": "#9B2C2C"}


def build_subject(analysis: Analysis) -> str:
    name = analysis.display_name()
    count = len(analysis.vignettes)
    return f"Deal archetypes: {name} ({count} investor frames)"


def _vignette_html(analysis: Analysis) -> str:
    blocks: List[str] = []
    for v in analysis.vignettes:
        colour = CONFIDENCE_COLOUR.get(v.confidence, "#5C6673")
        bullets = "".join(
            f"<li style='margin:0 0 3px'>{html.escape(b.statement)}</li>"
            for b in v.evidence
        )
        blocks.append(
            f"<div style='margin:0 0 18px;padding:0 0 14px;"
            f"border-bottom:1px solid #E3E8EE'>"
            f"<p style='margin:0 0 5px;font:700 14px/1.3 Arial,sans-serif;color:#111820'>"
            f"{v.number}. {html.escape(v.archetype)} "
            f"<span style='font:600 10px/1 Arial,sans-serif;color:{colour}'>"
            f"&#9679; {html.escape(v.confidence)}</span></p>"
            f"<p style='margin:0 0 6px;font:italic 13px/1.5 Arial,sans-serif;color:#1F4E79'>"
            f"{html.escape(v.investor_frame)}</p>"
            f"<p style='margin:0 0 6px;font:13px/1.5 Arial,sans-serif;color:#111820'>"
            f"{html.escape(v.why_it_fits)}</p>"
            + (
                f"<ul style='margin:0 0 6px;padding-left:18px;"
                f"font:12px/1.45 Arial,sans-serif;color:#5C6673'>{bullets}</ul>"
                if bullets
                else ""
            )
            + f"<p style='margin:0 0 4px;font:13px/1.5 Arial,sans-serif;color:#111820'>"
            f"{html.escape(v.investment_logic)}</p>"
            f"<p style='margin:0;font:600 12px/1.45 Arial,sans-serif;color:#9B2C2C'>"
            f"Key question: {html.escape(v.key_question)}</p>"
            f"<p style='margin:4px 0 0;font:11px/1.4 Arial,sans-serif;color:#8A9099'>"
            f"{html.escape(v.source_note())}</p>"
            f"</div>"
        )
    return "".join(blocks)


def build_html(analysis: Analysis, disclaimer: str) -> str:
    provenance = analysis.provenance
    description = analysis.description()
    dimensions = ", ".join(analysis.dimensions_covered())

    return f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#F6F8FA">
<div style="max-width:660px;margin:0 auto;background:#fff;border:1px solid #C9D1DA;
            border-radius:10px;padding:26px 28px">
  <h1 style="margin:0 0 2px;font:700 21px/1.25 Arial,sans-serif;color:#111820">
    {html.escape(analysis.display_name())}</h1>
  <p style="margin:0 0 4px;font:600 13px/1.4 Arial,sans-serif;color:#1F4E79">
    Investor Deal Archetypes</p>
  <p style="margin:0 0 20px;font:13px/1.45 Arial,sans-serif;color:#5C6673">
    {html.escape(description) if description else "One-page investor archetype summary"}</p>

  {_vignette_html(analysis)}

  <p style="margin:18px 0 0;padding-top:14px;border-top:1px solid #C9D1DA;
            font:11px/1.5 Arial,sans-serif;color:#5C6673">
    The one-page summary is attached as a PDF.<br>
    Frames span: {html.escape(dimensions) if dimensions else "n/a"}<br>
    Source: {html.escape(provenance.source_filename or "uploaded deck")}
    &middot; {provenance.source_page_count} slides
    &middot; {html.escape(provenance.model)}
    &middot; est. ${provenance.estimated_cost_usd:.3f}<br>
    {("<br>".join(html.escape(n) for n in
       (provenance.ingest_warnings + provenance.truncations)) + "<br>")
     if (provenance.ingest_warnings or provenance.truncations) else ""}
    {html.escape(disclaimer)}
  </p>
</div>
</body></html>"""


def build_text(analysis: Analysis, disclaimer: str) -> str:
    name = analysis.display_name()
    lines = [name, "=" * len(name), "Investor Deal Archetypes", ""]
    if analysis.description():
        lines += [analysis.description(), ""]

    for v in analysis.vignettes:
        lines.append(f"{v.number}. {v.archetype.upper()}  [{v.confidence} confidence]")
        lines.append(f"   Frame:    {v.investor_frame}")
        lines.append(f"   Fits:     {v.why_it_fits}")
        for bullet in v.evidence:
            lines.append(f"   - {bullet.statement}")
        lines.append(f"   Logic:    {v.investment_logic}")
        lines.append(f"   Question: {v.key_question}")
        if v.source_note():
            lines.append(f"   {v.source_note()}")
        lines.append("")

    provenance = analysis.provenance
    lines += [
        "The one-page summary is attached as a PDF.",
        f"Frames span: {', '.join(analysis.dimensions_covered()) or 'n/a'}",
        f"Source: {provenance.source_filename} ({provenance.source_page_count} slides), "
        f"{provenance.model}, est. ${provenance.estimated_cost_usd:.3f}",
    ]
    lines += provenance.ingest_warnings + provenance.truncations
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
    analysis: Analysis,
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
        "subject": build_subject(analysis),
        "html": build_html(analysis, disclaimer),
        "text": build_text(analysis, disclaimer),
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

    log.info("emailed %s to %s", analysis.display_name(), ", ".join(recipients))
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
