"""Tests for progress display behaviour."""

import logging
import unittest

from io import StringIO

from resource_pack_analyzer.progress import (
    ProgressDisplay,
)


class NonInteractiveStream(StringIO):

    def isatty(self) -> bool:
        return False


class InteractiveStream(StringIO):

    def isatty(self) -> bool:
        return True


class TestProgressDisplay(unittest.TestCase):

    def test_noninteractive_display_reports_stage_changes(self) -> None:
        stream = NonInteractiveStream()

        progress = ProgressDisplay(
            stream=stream,
        )

        progress.update(
            "Parsing",
            1,
            10,
        )

        progress.update(
            "Parsing",
            2,
            10,
        )

        progress.update(
            "Resolving",
            1,
            2,
        )

        output = stream.getvalue()

        self.assertIn("Parsing...", output)
        self.assertIn("Resolving...", output)

        self.assertEqual(
            output.count("Parsing..."),
            1,
        )

    def test_finish_marks_display_as_finished(self) -> None:
        stream = NonInteractiveStream()

        progress = ProgressDisplay(
            stream=stream,
        )

        progress.finish()

        self.assertTrue(progress.finished)

        progress.update(
            "Should not appear",
            1,
            2,
        )

        self.assertNotIn(
            "Should not appear",
            stream.getvalue(),
        )

    def test_fail_marks_display_as_finished(self) -> None:
        stream = NonInteractiveStream()

        progress = ProgressDisplay(
            stream=stream,
        )

        progress.fail("Test failure")

        self.assertTrue(progress.finished)

        self.assertIn(
            "Test failure",
            stream.getvalue(),
        )

    def test_interactive_display_uses_spinner(self) -> None:
        stream = InteractiveStream()

        progress = ProgressDisplay(
            stream=stream,
        )

        progress.update(
            "Parsing",
            1,
            10,
        )

        self.assertIn(
            "Parsing",
            stream.getvalue(),
        )

        self.assertTrue(
            any(
                spinner in stream.getvalue()
                    for spinner in ProgressDisplay.SPINNER
            ),
        )

    def test_logs_stage_changes(self) -> None:
        stream = NonInteractiveStream()

        logger = logging.getLogger(
            "test_progress_display",
        )

        logger.handlers.clear()
        logger.setLevel(logging.INFO)

        log_stream = StringIO()

        handler = logging.StreamHandler(log_stream)
        logger.addHandler(handler)

        try:
            progress = ProgressDisplay(
                stream=stream,
                logger=logger,
            )

            progress.update("Parsing", 1, 10)
            progress.update("Parsing", 2, 10)
            progress.update("Resolving", 1, 2)

            output = log_stream.getvalue()

            self.assertEqual(
                output.count("Stage started: Parsing"),
                1,
            )

            self.assertEqual(
                output.count("Stage started: Resolving"),
                1,
            )

        finally:
            logger.removeHandler(handler)
            handler.close()


if __name__ == "__main__":
    unittest.main()
