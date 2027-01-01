"""JSON logging for the verification entry points: stderr plus a rotating file in .logs/."""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path

from pythonjsonlogger.json import JsonFormatter

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / ".logs"
_LOG_FILE_BYTES = 5_000_000
_LOG_FILE_BACKUPS = 3
_FIELDS = "%(asctime)s %(levelname)s %(name)s %(filename)s %(lineno)d %(funcName)s %(message)s"
_RENAMED = {
    "asctime": "time",
    "levelname": "level",
    "filename": "file",
    "lineno": "line",
    "funcName": "func",
    "message": "msg",
}


def configure_logging(name: str) -> None:
    """Send records to stderr and to .logs/<name>.log as JSON lines. LOG_LEVEL picks the level."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = JsonFormatter(_FIELDS, rename_fields=_RENAMED, datefmt="%Y-%m-%dT%H:%M:%S%z")
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stderr),
        logging.handlers.RotatingFileHandler(
            LOG_DIR / f"{name}.log", maxBytes=_LOG_FILE_BYTES, backupCount=_LOG_FILE_BACKUPS
        ),
    ]
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(), handlers=handlers)
