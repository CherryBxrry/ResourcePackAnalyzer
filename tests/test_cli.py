"""Tests for command-line behaviour."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from resource_pack_analyzer.cli import (
    create_parser,
    main,
)
from tests.helpers.resource_packs import (
    write_entity,
    write_geometry,
    write_manifest,
    write_render_controller,
)


class TestResourcePackCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.target_root = self.root / "target"
        self.vanilla_root = self.root / "vanilla"

        self.target_root.mkdir()
        self.vanilla_root.mkdir()

        write_manifest(self.target_root)
        write_manifest(self.vanilla_root)

        write_geometry(
            self.target_root,
            "geometry.example",
        )

        write_entity(
            self.target_root,
            "minecraft:example",
            geometries={
                "default": "geometry.example",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.target_root,
            "controller.render.example",
            "Geometry.default",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_parser_requires_subcommand(self) -> None:
        parser = create_parser()

        with self.assertRaises(SystemExit):
            parser.parse_args([])

    def test_parser_requires_vanilla_directory(self) -> None:
        parser = create_parser()

        with self.assertRaises(SystemExit):
            parser.parse_args(
                [
                    "inspect",
                    str(self.target_root),
                ]
            )

    def test_parser_accepts_inspect_arguments(self) -> None:
        parser = create_parser()

        args = parser.parse_args(
            [
                "inspect",
                str(self.target_root),
                "--vanilla-directory",
                str(self.vanilla_root),
            ]
        )

        self.assertEqual(
            args.command,
            "inspect",
        )

        self.assertEqual(
            args.directory,
            self.target_root,
        )

        self.assertEqual(
            args.vanilla_directory,
            self.vanilla_root,
        )

    def test_parser_accepts_geometry_details(self) -> None:
        parser = create_parser()

        args = parser.parse_args(
            [
                "inspect",
                str(self.target_root),
                "--vanilla-directory",
                str(self.vanilla_root),
                "--geometry-details",
            ]
        )

        self.assertTrue(
            args.geometry_details,
        )

    def test_cli_completes_inspection_and_writes_report(self) -> None:
        output_path = self.root / "reports" / "analysis.json"
        log_path = self.root / "logs" / "analysis.log"

        argv = [
            "inspect",
            str(self.target_root),
            "--vanilla-directory",
            str(self.vanilla_root),
            "--report-file",
            str(output_path),
            "--log-file",
            str(log_path),
        ]

        output = StringIO()

        with redirect_stdout(output):
            with mock.patch(
                "sys.argv",
                ["resource_pack_analyzer", *argv],
            ):
                return_code = main()

        self.assertEqual(
            return_code,
            0,
        )

        self.assertTrue(output_path.is_file())
        self.assertTrue(log_path.is_file())

        self.assertIn(
            "RESOURCE PACK INSPECTION",
            output.getvalue(),
        )

        self.assertIn(
            "INSPECTION COMPLETE",
            output.getvalue(),
        )

        report = json.loads(
            output_path.read_text(
                encoding="utf-8",
            ),
        )

        self.assertEqual(
            report["schema_version"],
            "2.0",
        )

    def test_cli_can_print_geometry_details(self) -> None:
        output_path = self.root / "analysis.json"
        log_path = self.root / "analysis.log"

        argv = [
            "inspect",
            str(self.target_root),
            "--vanilla-directory",
            str(self.vanilla_root),
            "--report-file",
            str(output_path),
            "--log-file",
            str(log_path),
            "--geometry-details",
        ]

        output = StringIO()

        with redirect_stdout(output):
            with mock.patch(
                "sys.argv",
                ["resource_pack_analyzer", *argv],
            ):
                return_code = main()

        self.assertEqual(return_code, 0)

        self.assertIn(
            "GEOMETRY RESOLUTION DETAILS",
            output.getvalue(),
        )


if __name__ == "__main__":
    unittest.main()
