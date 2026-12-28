import logging
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.logging_config import (
    configure_logging,
)


class TestLoggingConfiguration(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        logger = logging.getLogger(
            "resource_pack_analyzer",
        )

        # Close handlers so temporary files can be removed.
        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

        self.temp_dir.cleanup()

    def test_creates_log_directory_and_file(self) -> None:
        log_file = (
            self.root
            / "logs"
            / "resource_pack_analyzer.log"
        )

        logger = configure_logging(log_file)

        logger.info("Test log entry")

        self.assertTrue(log_file.exists())

        contents = log_file.read_text(
            encoding="utf-8",
        )

        self.assertIn(
            "Test log entry",
            contents,
        )

        self.assertIn(
            "INFO",
            contents,
        )

    def test_appends_to_existing_log_file(self) -> None:
        log_file = self.root / "analyzer.log"

        logger = configure_logging(log_file)

        logger.info("First execution")

        # Configure logging a second time.
        logger = configure_logging(log_file)

        logger.info("Second execution")

        contents = log_file.read_text(
            encoding="utf-8",
        )

        self.assertIn(
            "First execution",
            contents,
        )

        self.assertIn(
            "Second execution",
            contents,
        )

        # Ensure configuring logging again did not create
        # duplicate handlers or duplicate log entries.
        self.assertEqual(
            contents.count("First execution"),
            1,
        )

        self.assertEqual(
            contents.count("Second execution"),
            1,
        )


if __name__ == "__main__":
    unittest.main()
