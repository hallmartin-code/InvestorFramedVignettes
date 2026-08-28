"""Provider-independent structured-generation interface.

The pipeline only ever calls :meth:`LLMClient.generate_structured`, so swapping
providers - or substituting a recorded fixture in tests - touches nothing but
this module.
"""

from __future__ import annotations

import base64
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import MAX_PDF_BYTES, MAX_PDF_PAGES, Settings
from app.utils.logging import get_logger

log = get_logger("llm")

# Opus 5 can decline on policy grounds; a server-side fallback rescues the call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FILES_BETA = "files-api-2025-04-14"

# Above this, a PDF is uploaded via the Files API rather than inlined. Base64
# inflates a file by a third, and the SDK copies it again while serialising the
# request body, so a large deck can exhaust memory before it ever leaves.
INLINE_MAX_BYTES = 4 * 1024 * 1024


class LLMError(RuntimeError):
    """Raised when the model could not produce a usable structured reply."""


@dataclass
class Attachment:
    """A source document sent alongside the prompt (currently PDF only)."""

    path: Path
    media_type: str = "application/pdf"


@dataclass
class LLMResult:
    """A structured reply plus what it cost to obtain."""

    payload: Dict[str, Any]
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    cached: bool = False


class LLMClient(ABC):
    """Generate a JSON object conforming to ``schema``."""

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        schema: Dict[str, Any],
        *,
        system: str = "",
        attachments: Optional[List[Attachment]] = None,
        label: str = "request",
    ) -> LLMResult:
        raise NotImplementedError


class AnthropicClient(LLMClient):
    """Claude implementation: schema-constrained, streamed, adaptive thinking.

    The reply is constrained by ``output_config.format`` rather than parsed out
    of prose, so a malformed answer fails loudly here instead of quietly
    reaching the one-pager.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or Settings.from_env()
        self._client = None

    # -- client -------------------------------------------------------
    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover
                raise LLMError(
                    "The anthropic SDK is not installed. Run: pip install anthropic"
                ) from exc
            if not self.settings.api_key:
                raise LLMError(
                    "No ANTHROPIC_API_KEY found. Set it in the environment, or copy "
                    ".env.example to .env and fill it in."
                )
            self._client = anthropic.Anthropic(
                api_key=self.settings.api_key, timeout=self.settings.timeout
            )
        return self._client

    # -- public API ---------------------------------------------------
    def generate_structured(
        self,
        prompt: str,
        schema: Dict[str, Any],
        *,
        system: str = "",
        attachments: Optional[List[Attachment]] = None,
        label: str = "request",
    ) -> LLMResult:
        import anthropic

        blocks, uploaded = self._attachment_blocks(attachments or [])
        content = blocks + [{"type": "text", "text": prompt}]
        kwargs: Dict[str, Any] = {
            "model": self.settings.model,
            "max_tokens": self.settings.max_tokens,
            "messages": [{"role": "user", "content": content}],
            "thinking": {"type": "adaptive"},
            "output_config": {
                "effort": self.settings.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        }
        if system:
            # Identical for every deck at a given stage, so cache the prefix.
            kwargs["system"] = [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ]

        try:
            message = self._request(kwargs, uploaded, label, anthropic)
        finally:
            self._delete_uploads(uploaded)

        stop = getattr(message, "stop_reason", "")
        if stop == "refusal":
            detail = getattr(getattr(message, "stop_details", None), "explanation", "") or ""
            raise LLMError(f"Claude declined to analyse this deck. {detail}".strip())
        if stop == "max_tokens":
            raise LLMError(
                f"The {label} reply hit the token ceiling and is incomplete. "
                "Try a shorter deck, or lower ONEPAGER_EFFORT."
            )

        _log_usage(message, self.settings.model, label)
        usage = getattr(message, "usage", None)
        return LLMResult(
            payload=_extract_json(message, label),
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            model=self.settings.model,
            cached=bool(getattr(usage, "cache_read_input_tokens", 0)),
        )

    # -- request ------------------------------------------------------
    def _request(
        self, kwargs: Dict[str, Any], uploaded: List[str], label: str, anthropic: Any
    ) -> Any:
        """One call, with the whole error surface turned into an LLMError."""
        try:
            return self._stream(kwargs, uploaded, use_fallbacks=True)
        except anthropic.BadRequestError as exc:
            if "fallback" not in str(exc).lower():
                raise LLMError(f"Claude rejected the {label} request: {exc}") from exc
            log.info("refusal fallbacks unavailable; retrying without them")
            return self._stream(kwargs, uploaded, use_fallbacks=False)
        except anthropic.AuthenticationError as exc:
            raise LLMError(
                "The ANTHROPIC_API_KEY was rejected. Check the key and try again."
            ) from exc
        except anthropic.PermissionDeniedError as exc:
            raise LLMError("This API key lacks permission for the Messages API.") from exc
        except anthropic.NotFoundError as exc:
            raise LLMError(f"Model '{self.settings.model}' is not available to this key.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Rate limited by the Claude API. Wait and retry.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(
                f"Could not reach the Claude API during {label}. Check network connectivity."
            ) from exc

    # -- attachments --------------------------------------------------
    def _attachment_blocks(
        self, attachments: List[Attachment]
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Document blocks, plus the ids of any files uploaded for this call."""
        blocks: List[Dict[str, Any]] = []
        uploaded: List[str] = []

        for item in attachments:
            try:
                size = item.path.stat().st_size
            except OSError as exc:
                log.warning("could not attach %s: %s", item.path.name, exc)
                continue

            if size > MAX_PDF_BYTES:
                log.warning(
                    "%s is %.1f MB, above the %d MB limit - sending extracted text only.",
                    item.path.name,
                    size / 1e6,
                    MAX_PDF_BYTES // (1024 * 1024),
                )
                continue
            if item.media_type == "application/pdf" and _page_count(item.path) > MAX_PDF_PAGES:
                log.warning(
                    "%s exceeds %d pages - sending extracted text only.",
                    item.path.name,
                    MAX_PDF_PAGES,
                )
                continue

            if size > INLINE_MAX_BYTES:
                file_id = self._upload(item)
                if file_id:
                    uploaded.append(file_id)
                    blocks.append(
                        {"type": "document", "source": {"type": "file", "file_id": file_id}}
                    )
                    continue
                # Upload failed - fall through and try inlining it instead.

            block = _inline_block(item)
            if block:
                blocks.append(block)

        return blocks, uploaded

    def _upload(self, item: Attachment) -> Optional[str]:
        try:
            with item.path.open("rb") as handle:
                result = self.client.beta.files.upload(
                    file=(item.path.name, handle, item.media_type)
                )
            log.debug("uploaded %s as %s", item.path.name, result.id)
            return result.id
        except Exception as exc:  # noqa: BLE001 - an upload is an optimisation, not a requirement
            log.warning("could not upload %s: %s", item.path.name, exc)
            return None

    def _delete_uploads(self, uploaded: List[str]) -> None:
        """Files persist until deleted; a web service would otherwise accumulate them."""
        for file_id in uploaded:
            try:
                self.client.beta.files.delete(file_id)
            except Exception as exc:  # noqa: BLE001 - cleanup must never fail the run
                log.debug("could not delete uploaded file %s: %s", file_id, exc)

    # -- transport ----------------------------------------------------
    def _stream(self, kwargs: Dict[str, Any], uploaded: List[str], use_fallbacks: bool) -> Any:
        """Streaming keeps a long reply inside the HTTP timeout."""
        betas: List[str] = [FILES_BETA] if uploaded else []
        if use_fallbacks:
            with self.client.beta.messages.stream(
                betas=betas + [FALLBACK_BETA], fallbacks="default", **kwargs
            ) as stream:
                return stream.get_final_message()
        if betas:
            with self.client.beta.messages.stream(betas=betas, **kwargs) as stream:
                return stream.get_final_message()
        with self.client.messages.stream(**kwargs) as stream:
            return stream.get_final_message()


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _inline_block(item: Attachment) -> Optional[Dict[str, Any]]:
    """Base64 a small file straight into the request body.

    Only reached for files under :data:`INLINE_MAX_BYTES`; anything larger goes
    through the Files API instead.
    """
    try:
        encoded = base64.standard_b64encode(item.path.read_bytes()).decode("ascii")
    except (OSError, MemoryError) as exc:
        log.warning("could not inline %s: %s", item.path.name, exc)
        return None
    return {
        "type": "document",
        "source": {"type": "base64", "media_type": item.media_type, "data": encoded},
    }


def _page_count(path: Path) -> int:
    try:
        import pymupdf

        with pymupdf.open(path) as doc:
            return doc.page_count
    except Exception:  # noqa: BLE001
        return 0


def _extract_json(message: Any, label: str) -> Dict[str, Any]:
    text = next((b.text for b in message.content if getattr(b, "type", "") == "text"), "")
    if not text.strip():
        raise LLMError(f"The model returned no content for the {label} request.")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"The {label} reply was not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise LLMError(f"The {label} reply was not a JSON object.")
    return payload


def _log_usage(message: Any, model: str, label: str) -> None:
    usage = getattr(message, "usage", None)
    if usage is None:  # pragma: no cover
        return
    log.info(
        "claude %s: model=%s in=%s out=%s cache_read=%s",
        label,
        model,
        getattr(usage, "input_tokens", "?"),
        getattr(usage, "output_tokens", "?"),
        getattr(usage, "cache_read_input_tokens", 0),
    )
