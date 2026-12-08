"""Business entity for one OpenRouter model-activity snapshot.

The legacy script's output contract is a raw JSON document, not a CSV row, so
this project deliberately does not introduce ``CsvDao``/``EntityBase`` field
mapping.  Keeping the payload untouched is what makes the migration
output-compatible; ``ModelActivitySnapshot`` only records the run metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ModelActivitySnapshot:
    permaslug: str
    variant: str
    status_code: int
    payload: Any
    fetched_at: datetime
    output_path: Path

    @property
    def filename(self) -> str:
        return self.output_path.name


__all__ = ["ModelActivitySnapshot"]
