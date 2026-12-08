"""Project-level settings for the sc-grape OpenRouter activity collector.

degree36 0.4 projects expose ``PROJECT_NAME`` and ``PATHS`` from
``settings.py``.  Values that describe the legacy script's behaviour are kept
here unchanged so the migration does not alter the output contract.
"""

from __future__ import annotations

from pathlib import Path

# degree36 project names use snake_case (the repository is named sc-grape).
PROJECT_NAME = "sc_grape"

BASE_DIR = Path(__file__).resolve().parent

# The legacy CLI writes its snapshot into the process working directory.  The
# effective directory is resolved at run time by OpenRouterActivityAction; do
# not capture Path.cwd() here, because a later chdir would make settings stale.

API_URL = "https://openrouter.ai/api/frontend/stats/model-activity"

DEFAULT_PERMASLUG = "openai/gpt-4o-mini-transcribe"
DEFAULT_VARIANT = "standard"

REQUEST_TIMEOUT = 30
PREVIEW_CHARS = 1000

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/148.0.0.0 Safari/537.36"
)

# Minimal degree36 0.4 PATHS mapping.  The target checkout may expose a
# ProjectPaths helper; if so, replace this dict with that type using the field
# names from the target version.  Nothing below captures the process cwd.
PATHS = {
    "base": BASE_DIR,
}

__all__ = [
    "API_URL",
    "BASE_DIR",
    "DEFAULT_PERMASLUG",
    "DEFAULT_VARIANT",
    "PATHS",
    "PREVIEW_CHARS",
    "PROJECT_NAME",
    "REQUEST_TIMEOUT",
    "USER_AGENT",
]
