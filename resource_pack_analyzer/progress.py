"""Terminal progress display."""

from __future__ import annotations

import logging
import sys
import time

from typing import TextIO


class ProgressDisplay:
    """Display throttled progress without flooding terminal output."""

    SPINNER = ("|", "/", "-", "\\")

    def __init__(
        self,
        stream: TextIO | None = None,
        logger: logging.Logger | None = None,
        *,
        minimum_interval: float = 0.08,
    ) -> None:
        self.stream = stream or sys.stderr
        self.logger = logger

        self.interactive = self.stream.isatty()

        self.minimum_interval = minimum_interval

        self.started_at = time.monotonic()
        self.last_render = 0.0

        self.last_stage = ""
        self.last_logged_stage = ""

        self.spinner_position = 0

        self.finished = False

    def update(
        self,
        stage: str,
        current: int = 0,
        total: int | None = None,
    ) -> None:
        """Update the displayed progress."""

        if self.finished:
            return

        now = time.monotonic()

        stage_changed = stage != self.last_stage

        if (
                not stage_changed
                and now - self.last_render < self.minimum_interval
                and (total is None or current != total)
        ):
            return

        self.last_stage = stage
        self.last_render = now

        if stage_changed and self.logger is not None:
            self.logger.info(
                "Stage started: %s",
                stage,
            )

        elapsed = now - self.started_at

        # -----------------------------------------------------
        # Progress text
        # -----------------------------------------------------

        if total is not None and total > 0:
            percentage = min(
                current / total,
                1.0,
            )

            percentage_text = f"{percentage:5.1%}"

            bar_width = 24

            filled = int(
                bar_width * percentage,
            )

            bar = (
                "\u2588" * filled
                + "\u2591" * (bar_width - filled)
            )

            progress_text = (
                f"{bar} {percentage_text} "
                f"{current:,}/{total:,}"
            )

        elif total == 0:
            progress_text = "No items to process"

        else:
            progress_text = f"{current:,} processed"

        # -----------------------------------------------------
        # Interactive terminal
        # -----------------------------------------------------

        if self.interactive:
            spinner = self.SPINNER[
                self.spinner_position % len(self.SPINNER)
            ]

            self.spinner_position += 1

            message = (
                f"\r{spinner} {stage:<36} "
                f"{progress_text:<43} "
                f"{elapsed:6.1f}s"
            )

            self.stream.write(message)
            self.stream.flush()

            return

        # -----------------------------------------------------
        # Redirected output
        # -----------------------------------------------------

        if stage != self.last_logged_stage:
            self.stream.write(
                f"{stage}...\n",
            )

            self.stream.flush()

            self.last_logged_stage = stage

    def finish(
        self,
        message: str = "Inspection complete",
    ) -> None:
        """Finish the display."""

        if self.finished:
            return

        elapsed = time.monotonic() - self.started_at

        if self.interactive:
            self.stream.write(
                f"\r{' ' * 120}\r"
                f"\u2713 {message} ({elapsed:.1f}s)\n",
            )
        else:
            self.stream.write(
                f"{message} ({elapsed:.1f}s)\n",
            )

        self.stream.flush()

        self.finished = True

        if self.logger is not None:
            self.logger.info(
                "%s (%.2f seconds)",
                message,
                elapsed,
            )

    def fail(
        self,
        message: str = "Inspection failed",
    ) -> None:
        """Finish the display after an error."""

        if self.finished:
            return

        if self.interactive:
            self.stream.write(
                f"\r{' ' * 120}\r",
            )

        self.stream.write(
            f"! {message}\n",
        )

        self.stream.flush()

        self.finished = True

        if self.logger is not None:
            self.logger.error(
                "%s",
                message,
            )
