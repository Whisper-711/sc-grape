"""degree36 Action implementing the legacy OpenRouter activity snapshot.

The stdout contract and the JSON file written here are byte-for-byte copies of
the pre-migration ``openrouter.py`` behaviour.  Only the code organisation and
the degree36 Action base changed.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, TextIO

from downloader import OpenRouterActivityDownloader
from entity import ModelActivitySnapshot
from framework import HttpActionBase
from settings import DEFAULT_PERMASLUG, DEFAULT_VARIANT, PREVIEW_CHARS

DEFAULT_FILENAME_STEM = "gpt4o_mini_transcribe_activity"

# The legacy stem cannot be derived mechanically from the permaslug
# ("gpt-4o" became "gpt4o"), so keep an explicit mapping for known models.
LEGACY_FILENAME_STEMS = {
    "openai/gpt-4o-mini-transcribe": DEFAULT_FILENAME_STEM,
}


def build_filename(permaslug: str, now: datetime) -> str:
    """Return the legacy timestamped filename for ``permaslug``.

    Known models keep their exact historical stem.  Other models get a
    deterministic stem so the new ``--permaslug`` option stays useful.
    """

    stem = LEGACY_FILENAME_STEMS.get(permaslug)
    if stem is None:
        model = permaslug.rsplit("/", 1)[-1]
        slug = "".join(
            char if char.isalnum() else "_" for char in model
        ).strip("_").lower()
        stem = "{}_activity".format(slug or "model")

    return "{}_{}.json".format(stem, now.strftime("%Y%m%d_%H%M%S"))


def status_lines(
    status_code: int,
    body_text: str,
    preview_chars: int = PREVIEW_CHARS,
) -> List[str]:
    """Return the status block in the legacy script's print granularity.

    Emitting these chunks separately (instead of one concatenated string) keeps
    partial-stdout behaviour identical if an encoding error occurs mid-block.
    """

    return [
        "=" * 60 + "\n",
        "状态码: {}\n".format(status_code),
        "=" * 60 + "\n",
        "\n前{}字符:\n\n".format(preview_chars),
        body_text[:preview_chars] + "\n",
    ]


def render_status(
    status_code: int,
    body_text: str,
    preview_chars: int = PREVIEW_CHARS,
) -> str:
    """Render the status banner and body preview printed before JSON parsing."""

    return "".join(status_lines(status_code, body_text, preview_chars))


def render_saved(filename: str) -> str:
    """Render the line printed only after the snapshot was written."""

    return "\n数据已保存到: {}\n".format(filename)


def render_success(
    status_code: int,
    body_text: str,
    filename: str,
    preview_chars: int = PREVIEW_CHARS,
) -> str:
    """Render the combined successful stdout block (status + saved line)."""

    return render_status(status_code, body_text, preview_chars) + render_saved(
        filename
    )


def render_error(error: BaseException) -> str:
    """Render the exact stdout block used by the legacy failure path."""

    return "\n请求失败:\n{}\n".format(str(error))


class OpenRouterActivityAction(HttpActionBase):
    """Fetch one OpenRouter model-activity snapshot and save the raw JSON."""

    def __init__(
        self,
        *,
        downloader: Optional[OpenRouterActivityDownloader] = None,
        output_dir: Optional[Path] = None,
        stdout: Optional[TextIO] = None,
        clock: Optional[Callable[[], datetime]] = None,
        permaslug: str = DEFAULT_PERMASLUG,
        variant: str = DEFAULT_VARIANT,
        preview_chars: int = PREVIEW_CHARS,
    ) -> None:
        self.downloader = (
            downloader if downloader is not None else OpenRouterActivityDownloader()
        )
        self.output_dir = Path(output_dir) if output_dir is not None else Path.cwd()
        self.stdout = stdout if stdout is not None else sys.stdout
        self.clock = clock if clock is not None else datetime.now
        self.permaslug = permaslug
        self.variant = variant
        self.preview_chars = preview_chars
        self.snapshot: Optional[ModelActivitySnapshot] = None

    def run(self) -> None:
        """Execute the action.

        ``run`` is kept explicit (instead of relying on the base implementation)
        so the original single-shot semantics are guaranteed: no retries, no
        cleanup hooks and no swallowed exit status.
        """

        self.on_run()
        return None

    def on_run(self) -> None:
        try:
            response = self.downloader.download(self.permaslug, self.variant)

            # Legacy order: print the status banner and preview before parsing.
            for chunk in status_lines(
                response.status_code,
                response.text,
                self.preview_chars,
            ):
                self._emit(chunk)

            data = response.json()

            # One clock read only: the printed filename and the written file must
            # never disagree because the run crossed a second boundary.
            now = self.clock()
            filename = build_filename(self.permaslug, now)
            output_path = self.output_dir / filename
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with output_path.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)

            self._emit(render_saved(filename))

            self.snapshot = ModelActivitySnapshot(
                permaslug=self.permaslug,
                variant=self.variant,
                status_code=response.status_code,
                payload=data,
                fetched_at=now,
                output_path=output_path,
            )
        except Exception as error:  # noqa: BLE001 - legacy CLI swallowed failures
            self.snapshot = None
            self._emit(render_error(error))
        finally:
            self._close_downloader()

    def _close_downloader(self) -> None:
        close = getattr(self.downloader, "close", None)
        if close is None:
            return
        try:
            close()
        except Exception:  # noqa: BLE001 - cleanup must not mask the result
            pass

    def _emit(self, text: str) -> None:
        print(text, end="", file=self.stdout)


__all__ = [
    "DEFAULT_FILENAME_STEM",
    "LEGACY_FILENAME_STEMS",
    "OpenRouterActivityAction",
    "build_filename",
    "render_error",
    "render_saved",
    "render_status",
    "render_success",
    "status_lines",
]
