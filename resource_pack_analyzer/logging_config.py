"""Application logging configuration."""

from __future__ import annotations

import logging

from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "resource_pack_analyzer"

MAX_LOG_SIZE = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 5


def configure_logging(
    log_path: Path,
    *,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure application logging to a rotating file."""

    log_path = Path(log_path).expanduser()

    log_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger = logging.getLogger(LOGGER_NAME)

    logger.setLevel(level)
    logger.propagate = False

    # Remove handlers installed by previous configuration calls.
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=MAX_LOG_SIZE,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )

    file_handler.setLevel(level)

    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s "
            "%(levelname)-8s "
            "%(name)s: "
            "%(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)

    logger.info(
        "Logging configured: %s",
        log_path.resolve(),
    )

    return logger


def close_logging(
    logger: logging.Logger | None = None,
) -> None:
    """Flush, close and remove the configured logging handlers."""

    if logger is None:
        logger = logging.getLogger(LOGGER_NAME)

    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)

        try:
            handler.flush()
        finally:
            handler.close()
