#!/usr/bin/env python3
"""Generate a one-page investor deal summary from a pitch deck.

    python main.py deck.pdf
    python main.py deck.pptx --output ./output
    python main.py --template
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.analysis.llm_client import LLMError
from app.config import SUPPORTED_SUFFIXES, Settings
from app.ingestion.errors import IngestionError
from app.output.pdf_generator import LayoutOverflowError
from app.pipeline import run
from app.utils.logging import configure, step

EXIT_OK = 0
EXIT_INPUT_ERROR = 1
EXIT_ANALYSIS_ERROR = 2
EXIT_RENDER_ERROR = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=(
            "Analyse a pitch deck with Claude and render a one-page investor deal "
            "summary (PDF + JSON), grounded entirely in the deck's own content."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Outputs, written to the output directory:\n"
            "  <company>_onepager.pdf    the one-page summary\n"
            "  <company>_onepager.json   every field with confidence and slide citations\n"
            "\n"
            "Each run is emailed to REPORT_EMAIL_TO (default Info@tencapital.group)\n"
            "when RESEND_API_KEY is set. Use --no-email to suppress it.\n"
        ),
    )
    parser.add_argument(
        "deck",
        nargs="?",
        help=f"Pitch deck to analyse ({', '.join(SUPPORTED_SUFFIXES)})",
    )
    parser.add_argument("-o", "--output", default="output", help="Output directory")
    parser.add_argument("--no-json", action="store_true", help="Write only the PDF")
    parser.add_argument(
        "--no-email", action="store_true", help="Do not email the result"
    )
    parser.add_argument(
        "--email-to",
        default="",
        help="Override the recipient (default: REPORT_EMAIL_TO, else Info@tencapital.group)",
    )
    parser.add_argument(
        "--no-attach",
        action="store_true",
        help="Do not attach the source PDF (text only; image-only slides go unread)",
    )
    parser.add_argument("--model", help="Override the model id")
    parser.add_argument(
        "--effort",
        choices=("low", "medium", "high", "xhigh", "max"),
        help="Override reasoning effort",
    )
    parser.add_argument(
        "--template",
        action="store_true",
        help="Regenerate templates/DOCUMENT_STRUCTURE.md and exit",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    configure("DEBUG" if args.verbose else "INFO")

    if args.template:
        from app.output.document_structure import write_template

        step(f"Wrote {write_template()}")
        return EXIT_OK

    if not args.deck:
        build_parser().print_help()
        return EXIT_INPUT_ERROR

    settings = Settings.from_env()
    if args.model:
        settings.model = args.model
    if args.effort:
        settings.effort = args.effort
    if args.no_attach:
        settings.attach_pdf = False

    if not settings.available:
        step(
            "No ANTHROPIC_API_KEY found.\n"
            "Set it in the environment, or copy .env.example to .env and fill it in."
        )
        return EXIT_INPUT_ERROR

    try:
        step(f"Reading {Path(args.deck).name} ...")
        result = run(
            args.deck,
            args.output,
            settings=settings,
            write_json=not args.no_json,
            send_email=not args.no_email,
            email_to=args.email_to,
        )
    except IngestionError as exc:
        step(f"Could not read the deck: {exc}")
        return EXIT_INPUT_ERROR
    except LLMError as exc:
        step(f"Analysis failed: {exc}")
        return EXIT_ANALYSIS_ERROR
    except LayoutOverflowError as exc:
        step(f"Could not fit the content on one page: {exc}")
        return EXIT_RENDER_ERROR

    document = result.document
    flagged = document.flagged_fields()

    step("")
    step(f"  Deck        {Path(result.deck.source_path).name}")
    step(f"  Slides      {result.deck.slide_count} ({result.deck.text_slide_count} with text)")
    step(f"  Company     {document.display_name()}")
    step(f"  Slots       {document.known_count()} of {len(document.fields())} populated")
    step(f"  Low conf.   {len(flagged)}" + (f" ({', '.join(flagged)})" if flagged else ""))
    step(f"  Cost        ${document.provenance.estimated_cost_usd:.3f}")
    step(f"  PDF         {result.pdf_path}")
    if result.json_path:
        step(f"  JSON        {result.json_path}")
    step(f"  Email       {result.email.summary()}")
    for warning in document.provenance.ingest_warnings + document.provenance.truncations:
        step(f"  Note        {warning}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
