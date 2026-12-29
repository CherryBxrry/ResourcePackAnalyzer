"""Tests for application logging configuration."""

import logging
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.logging_config import (
    LOGGER_NAME,
    configure_logging,
)


class TestLoggingConfiguration(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        logger = logging.getLogger(LOGGER_NAME)

        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()

        self.temp_dir.cleanup()

    def test_creates_log_directory_and_file(self) -> None:
        log_path = (
            self.root
            / "logs"
            / "application.log"
        )

        logger = configure_logging(log_path)

        logger.info("Test message")

        self.assertTrue(log_path.is_file())

        self.assertIn(
            "Test message",
            log_path.read_text(encoding="utf-8"),
        )

    def test_creates_parent_directories(self) -> None:
        log_path = (
            self.root
            / "nested"
            / "logs"
            / "application.log"
        )

        configure_logging(log_path)

        self.assertTrue(
            log_path.parent.is_dir(),
        )

    def test_reconfiguration_does_not_duplicate_handlers(self) -> None:
        log_path = self.root / "application.log"

        logger = configure_logging(log_path)
        logger = configure_logging(log_path)

        self.assertEqual(
            len(logger.handlers),
            1,
        )

    def test_uses_expected_logger_name(self) -> None:
        logger = configure_logging(
            self.root / "application.log",
        )

        self.assertEqual(
            logger.name,
            LOGGER_NAME,
        )

    def test_logger_does_not_propagate(self) -> None:
        logger = configure_logging(
            self.root / "application.log",
        )

        self.assertFalse(logger.propagate)


if __name__ == "__main__":
    unittest.main()
