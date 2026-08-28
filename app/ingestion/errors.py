"""Ingestion failures the CLI can report in plain language (section 19)."""

from __future__ import annotations


class IngestionError(RuntimeError):
    """Base class for every deck-reading failure."""


class UnsupportedFormatError(IngestionError):
    pass


class EncryptedDeckError(IngestionError):
    pass


class CorruptDeckError(IngestionError):
    pass


class EmptyDeckError(IngestionError):
    """The file opened, but there is not enough text to analyse."""
