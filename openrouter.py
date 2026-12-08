#!/usr/bin/env python3
"""Fetch OpenRouter model-activity stats and save the JSON snapshot.

This is the degree36 version of the original one-shot script.  Running it with
no arguments behaves exactly like the pre-migration file: it performs one GET
request, prints the status banner and the first 1000 characters, then writes
``gpt4o_mini_transcribe_activity_<YYYYmmdd_HHMMSS>.json`` into the current
working directory and prints the saved filename.

Optional flags (``--permaslug``, ``--variant``, ``--output-dir``, ``--timeout``
and ``--preview-chars``) only add configuration; their defaults reproduce the
legacy values.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

# degree36's flat layout imports sibling modules directly.  When this file is
# loaded by a runner that does not add the project directory to sys.path, make
# the sibling modules importable without changing the CLI behaviour.
_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_DIR not in sys.path:
    sys.path.insert(0, _PROJECT_DIR)

from action import OpenRouterActivityAction  # noqa: E402
from downloader import OpenRouterActivityDownloader  # noqa: E402
from settings import (  # noqa: E402
    DEFAULT_PERMASLUG,
    DEFAULT_VARIANT,
    PREVIEW_CHARS,
    REQUEST_TIMEOUT,
)


def positive_timeout(value: str) -> float:
    """argparse type for ``--timeout``: a finite number of seconds above zero.

    ``requests`` requires a positive timeout; rejecting bad input here keeps the
    error a normal CLI usage error instead of a mid-request exception.
    """

    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "timeout must be a number of seconds, got {!r}".format(value)
        )
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError(
            "timeout must be a finite number greater than 0, got {!r}".format(
                value
            )
        )
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch OpenRouter model-activity stats and save the raw JSON "
            "snapshot (legacy-compatible CLI)."
        )
    )
    parser.add_argument(
        "--permaslug",
        default=DEFAULT_PERMASLUG,
        help="OpenRouter model permaslug (default: %(default)s)",
    )
    parser.add_argument(
        "--variant",
        default=DEFAULT_VARIANT,
        help="Activity variant (default: %(default)s)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for the JSON snapshot (default: current directory)",
    )
    parser.add_argument(
        "--timeout",
        type=positive_timeout,
        default=REQUEST_TIMEOUT,
        metavar="SECONDS",
        help=(
            "HTTP request timeout in seconds; must be a finite number > 0 "
            "(default: %(default)s)"
        ),
    )
    parser.add_argument(
        "--preview-chars",
        type=int,
        default=PREVIEW_CHARS,
        help="Characters of the body printed to stdout (default: %(default)s)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    downloader = OpenRouterActivityDownloader(timeout=args.timeout)
    action = OpenRouterActivityAction(
        downloader=downloader,
        output_dir=args.output_dir,
        permaslug=args.permaslug,
        variant=args.variant,
        preview_chars=args.preview_chars,
    )
    action.run()

    # The legacy script printed request failures but still exited successfully.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
