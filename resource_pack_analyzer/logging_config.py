import logging

from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "resource_pack_analyzer"

DEFAULT_LOG_FILE = (
    Path("logs")
    / "resource_pack_analyzer.log"
)


def configure_logging(
    log_file: Path = DEFAULT_LOG_FILE,
) -> logging.Logger:
    """
    Configure persistent application logging.

    Logs are written to a rotating UTF-8 log file.
    Existing log files are appended to until rotation is required.

    The log file is separate from the resource pack being analysed.
    """

    log_file = log_file.expanduser()

    # Create the log directory if it does not exist.
    log_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger = logging.getLogger(LOGGER_NAME)

    logger.setLevel(logging.INFO)

    # Prevent duplicate output through the root logger.
    logger.propagate = False

    # Remove previously configured handlers.
    #
    # This is important when configure_logging() is called
    # more than once, especially during testing.
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    # Rotate the log when it reaches approximately 2 MB.
    #
    # Keep the three previous log files.
    file_handler = RotatingFileHandler(
        filename=log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )

    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s | "
            "%(levelname)-8s | "
            "%(name)s | "
            "%(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler.setFormatter(formatter)

    logger.addHandler(file_handler)

    return logger
