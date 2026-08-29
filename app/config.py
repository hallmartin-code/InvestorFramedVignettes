"""Configuration, read from the environment (and a local .env if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

try:  # optional - the app runs fine with plain environment variables
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
PROMPTS_DIR = APP_DIR / "prompts"

DEFAULT_MODEL = "claude-opus-5"
DEFAULT_EFFORT = "high"
MAX_TOKENS = 32000

# Anthropic PDF attachment limits.
MAX_PDF_BYTES = 30 * 1024 * 1024
MAX_PDF_PAGES = 100

SUPPORTED_SUFFIXES = (".pdf", ".pptx", ".ppt")


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off", "")


@dataclass
class Settings:
    api_key: Optional[str] = None
    model: str = DEFAULT_MODEL
    effort: str = DEFAULT_EFFORT
    max_tokens: int = MAX_TOKENS
    attach_pdf: bool = True
    timeout: float = 600.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
            model=os.environ.get("ONEPAGER_MODEL", DEFAULT_MODEL),
            effort=os.environ.get("ONEPAGER_EFFORT", DEFAULT_EFFORT),
            attach_pdf=_flag("ONEPAGER_ATTACH_PDF", True),
            timeout=float(os.environ.get("ONEPAGER_TIMEOUT", "600")),
            log_level=os.environ.get("ONEPAGER_LOG_LEVEL", "INFO").upper(),
        )

    @property
    def available(self) -> bool:
        return bool(self.api_key)


@dataclass
class LayoutSettings:
    """Typography and spacing, in points, per sections 11-12 of the spec.

    These are the *preferred* values. The layout fitter is allowed to walk them
    down through a bounded set of steps to reach one page, and no further.
    """

    page_width: float = 612.0  # US Letter portrait
    page_height: float = 792.0
    margin_x: float = 46.0
    margin_top: float = 40.0
    margin_bottom: float = 34.0

    company_size: float = 20.0
    subtitle_size: float = 10.5
    description_size: float = 8.6
    archetype_size: float = 10.5
    label_size: float = 6.6
    body_size: float = 8.4
    evidence_size: float = 8.2
    source_size: float = 6.6
    footer_size: float = 6.8

    # Hard floors - section 12 forbids shrinking body text below ~7.5pt.
    min_body_size: float = 7.5
    min_evidence_size: float = 7.5
    min_archetype_size: float = 9.5

    card_gap: float = 7.0
    card_padding: float = 6.0
    line_leading: float = 1.22
    min_card_gap: float = 3.0
    min_card_padding: float = 3.0
    min_line_leading: float = 1.10

    # Institutional palette - restrained, print-safe.
    ink: str = "#111820"
    muted: str = "#5C6673"
    rule: str = "#C9D1DA"
    accent: str = "#1F4E79"
    card_bg: str = "#F6F8FA"

    font_candidates: List[str] = field(
        default_factory=lambda: ["Open Sans", "Arial", "Helvetica", "DejaVu Sans"]
    )

# Sends from the verified tencapital.group domain. Resend's shared sender
# (onboarding@resend.dev) is deliberately not the default: it only reaches the
# Resend account owner's own address and 403s on anything else, which looks
# like a broken integration rather than a configuration gap.
DEFAULT_FROM = "TEN Capital <reports@tencapital.group>"

# Every generation is reported here unless REPORT_EMAIL_TO overrides it.
DEFAULT_REPORT_TO = "Info@tencapital.group"


@dataclass
class EmailSettings:
    """Delivery of the finished one-pager. Absent config disables it quietly."""

    api_key: Optional[str] = None
    from_addr: str = DEFAULT_FROM
    default_to: str = DEFAULT_REPORT_TO
    reply_to: str = ""
    attach_json: bool = False
    enabled: bool = True
    timeout: float = 20.0

    @classmethod
    def from_env(cls) -> "EmailSettings":
        return cls(
            api_key=os.environ.get("RESEND_API_KEY") or None,
            from_addr=os.environ.get("RESEND_FROM", DEFAULT_FROM),
            default_to=os.environ.get("REPORT_EMAIL_TO", DEFAULT_REPORT_TO),
            reply_to=os.environ.get("RESEND_REPLY_TO", ""),
            attach_json=_flag("REPORT_EMAIL_ATTACH_JSON", False),
            enabled=_flag("REPORT_EMAIL_ENABLED", True),
        )

    @property
    def available(self) -> bool:
        return bool(self.api_key)
