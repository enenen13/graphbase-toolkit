from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import jsonlines


def read_jsonl(path: str | Path) -> Iterator[dict[str, Any]]:
    with jsonlines.open(str(path)) as reader:
        yield from reader


def write_jsonl(path: str | Path, items: Iterable[dict[str, Any]]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with jsonlines.open(str(path), mode="w") as writer:
        for item in items:
            writer.write(item)
