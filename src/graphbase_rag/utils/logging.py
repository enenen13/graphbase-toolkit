from __future__ import annotations

import logging

from rich.logging import RichHandler

_INITIALISED = False


def get_logger(name: str = "graphbase_rag", level: int = logging.INFO) -> logging.Logger:
    global _INITIALISED
    if not _INITIALISED:
        logging.basicConfig(
            level=level,
            format="%(message)s",
            datefmt="[%X]",
            handlers=[RichHandler(rich_tracebacks=True)],
        )
        _INITIALISED = True
    return logging.getLogger(name)
