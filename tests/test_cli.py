import json
import logging
import tempfile
import unittest

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from resource_pack_analyzer.cli import main, print_inspection
from resource_pack_analyzer.inspection import inspect_resource_pack


def write_json_to(
    root: Path,
    relative_path: str,
    data: dict,
) -> None:
    path = root / relative_path

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file)


class TestResourcePackCli(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.vanilla_temp_dir = tempfile.TemporaryDirectory()
        self.vanilla_root = Path(self.vanilla_temp_dir.name)

        self.log_temp_dir = tempfile.TemporaryDirectory()

        self.create_resource_pack()
        self.create_vanilla_resource_pack()

    def tearDown(self) -> None:
        logger = logging.getLogger(
            "resource_pack_analyzer",
        )

        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

        self.temp_dir.cleanup()
        self.vanilla_temp_dir.cleanup()
        self.log_temp_dir.cleanup()

    def write_json(
        self,
        relative_path: str,
        data: dict,
    ) -> None:
        write_json_to(
            self.root,
            relative_path,
            data,
        )

    def create_resource_pack(self) -> None:
        self.write_json(
            "manifest.json",
            {
                "format_version": 2,
                "header": {
                    "name": "Test Add-on",
                    "description": "Test fixture",
                    "uuid": "33333333-3333-4333-8333-333333333333",
                    "version": [1, 0, 0],
                    "min_engine_version": [1, 20, 0],
                },
                "modules": [
                    {
                        "type": "resources",
                        "uuid": "44444444-4444-4444-8444-444444444444",
                        "version": [1, 0, 0],
                    },
                ],
            },
        )

        self.write_json(
            "entity/example.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:example",
                        "geometry": {
                            "baby": "geometry.baby",
                            "default": "geometry.default",
                        },
                        "render_controllers": [
                            {
                                "controller.render.example": "q.is_sheared",
                            },
                        ],
                    },
                },
            },
        )

        self.write_json(
            "models/example.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.baby",
                        },
                        "bones": [],
                    },
                    {
                        "description": {
                            "identifier": "geometry.default",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        self.write_json(
            "render_controllers/example.json",
            {
                "render_controllers": {
                    "controller.render.example": {
                        "geometry": (
                            "q.is_baby ? "
                            "Geometry.baby : Geometry.default"
                        ),
                    },
                },
            },
        )

    def create_vanilla_resource_pack(self) -> None:
        write_json_to(
            self.vanilla_root,
            "manifest.json",
            {
                "format_version": 2,
                "header": {
                    "name": "Test Vanilla Resource Pack",
                    "description": "Test fixture",
                    "uuid": "11111111-1111-4111-8111-111111111111",
                    "version": [1, 0, 0],
                    "min_engine_version": [1, 20, 0],
                },
                "modules": [
                    {
                        "type": "resources",
                        "uuid": "22222222-2222-4222-8222-222222222222",
                        "version": [1, 0, 0],
                    },
                ],
            },
        )

    def test_print_inspection_includes_geometry_summary(self) -> None:
        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

        output = StringIO()

        with redirect_stdout(output):
            print_inspection(result)

        report = output.getvalue()

        self.assertIn(
            "RENDER-CONTROLLER GEOMETRY",
            report,
        )

        self.assertIn(
            "Controllers with geometry: 1",
            report,
        )

        self.assertIn(
            "Possible geometry selections: 2",
            report,
        )

        self.assertIn(
            "resolved",
            report,
        )

        # Detailed resolution information should be opt-in.
        self.assertNotIn(
            "Activation condition:",
            report,
        )

        self.assertIn(
            "VANILLA RESOURCE PACK",
            report,
        )

        self.assertIn(
            str(self.vanilla_root),
            report,
        )

        self.assertIn(
            "1.20.0",
            report,
        )

    def test_geometry_details_flag_prints_resolution_information(
        self,
    ) -> None:
        output = StringIO()

        report_file = (
            Path(self.log_temp_dir.name)
            / "reports"
            / "geometry_report.json"
        )

        with (
            patch(
                "sys.argv",
                [
                    "resource_pack_analyzer",
                    "inspect",
                    str(self.root),
                    "--vanilla-directory",
                    str(self.vanilla_root),
                    "--geometry-details",
                    "--report-file",
                    str(report_file),
                ],
            ),
            redirect_stdout(output),
        ):
            main()

        report = output.getvalue()

        self.assertIn(
            "GEOMETRY RESOLUTION DETAILS",
            report,
        )

        self.assertIn(
            "Owner:      minecraft:example",
            report,
        )

        self.assertIn(
            "Controller: controller.render.example",
            report,
        )

        self.assertIn(
            "Activation condition: q.is_sheared",
            report,
        )

        self.assertIn(
            "when q.is_baby",
            report,
        )

        self.assertIn(
            "unless q.is_baby",
            report,
        )

        self.assertIn(
            "geometry.baby",
            report,
        )

        self.assertIn(
            "geometry.default",
            report,
        )

    def test_cli_creates_diagnostic_log(self) -> None:
        log_file = (
            Path(self.log_temp_dir.name)
            / "logs"
            / "inspection.log"
        )

        report_file = (
            Path(self.log_temp_dir.name)
            / "reports"
            / "inspection.json"
        )

        with patch(
                "sys.argv",
                [
                    "resource_pack_analyzer",
                    "inspect",
                    str(self.root),
                    "--vanilla-directory",
                    str(self.vanilla_root),
                    "--log-file",
                    str(log_file),
                    "--report-file",
                    str(report_file),
                ],
        ):
            main()

        # ---------------------------------------------------------
        # Diagnostic log
        # ---------------------------------------------------------

        self.assertTrue(log_file.exists())

        contents = log_file.read_text(
            encoding="utf-8",
        )

        self.assertIn(
            "Starting inspection",
            contents,
        )

        self.assertIn(
            "Stage started: Discovering JSON files",
            contents,
        )

        self.assertIn(
            "Index build complete",
            contents,
        )

        self.assertIn(
            "Inspection summary",
            contents,
        )

        self.assertIn(
            "Render-controller geometry summary",
            contents,
        )

        self.assertIn(
            "JSON analysis report written",
            contents,
        )

        self.assertIn(
            "Inspection report generated successfully",
            contents,
        )

        # ---------------------------------------------------------
        # JSON analysis report
        # ---------------------------------------------------------

        self.assertTrue(report_file.exists())

        report = json.loads(
            report_file.read_text(
                encoding="utf-8",
            ),
        )

        self.assertEqual(
            report["schema_version"],
            "1.0",
        )

        self.assertIn(
            "resource_pack",
            report,
        )

        self.assertIn(
            "summary",
            report,
        )

        self.assertIn(
            "definitions",
            report,
        )

        self.assertIn(
            "analyses",
            report,
        )

    def test_geometry_warning_log_includes_source_expression(
        self,
    ) -> None:
        self.write_json(
            "render_controllers/example.json",
            {
                "render_controllers": {
                    "controller.render.example": {
                        "geometry": "Geometry.default +",
                    },
                },
            },
        )

        log_file = (
            Path(self.log_temp_dir.name)
            / "logs"
            / "geometry_issue.log"
        )

        report_file = (
            Path(self.log_temp_dir.name)
            / "reports"
            / "geometry_issue.json"
        )

        with patch(
                "sys.argv",
                [
                    "resource_pack_analyzer",
                    "inspect",
                    str(self.root),
                    "--vanilla-directory",
                    str(self.vanilla_root),
                    "--log-file",
                    str(log_file),
                    "--report-file",
                    str(report_file),
                ],
        ):
            main()

        contents = log_file.read_text(
            encoding="utf-8",
        )

        self.assertIn(
            "Render-controller geometry issue:",
            contents,
        )

        self.assertIn(
            "controller.render.example",
            contents,
        )

        self.assertIn(
            "expression='Geometry.default +'",
            contents,
        )

    def test_cli_reports_target_and_vanilla_issues_once(
        self,
    ) -> None:
        # ---------------------------------------------------------
        # Create one parsing failure in each resource pack
        # ---------------------------------------------------------

        target_broken_file = self.root / "target_broken.json"

        target_broken_file.write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        vanilla_broken_file = (
            self.vanilla_root / "vanilla_broken.json"
        )

        vanilla_broken_file.write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        log_file = (
            Path(self.log_temp_dir.name)
            / "logs"
            / "issues.log"
        )

        report_file = (
            Path(self.log_temp_dir.name)
            / "reports"
            / "issues.json"
        )

        output = StringIO()

        # ---------------------------------------------------------
        # Run CLI
        # ---------------------------------------------------------

        with (
            patch(
                "sys.argv",
                [
                    "resource_pack_analyzer",
                    "inspect",
                    str(self.root),
                    "--vanilla-directory",
                    str(self.vanilla_root),
                    "--log-file",
                    str(log_file),
                    "--report-file",
                    str(report_file),
                ],
            ),
            redirect_stdout(output),
        ):
            main()

        terminal_output = output.getvalue()

        log_contents = log_file.read_text(
            encoding="utf-8",
        )

        # ---------------------------------------------------------
        # Terminal output
        # ---------------------------------------------------------

        self.assertIn(
            "VANILLA RESOURCE PACK INDEXING ISSUES",
            terminal_output,
        )

        self.assertIn(
            "RESOURCE PACK INDEXING ISSUES",
            terminal_output,
        )

        self.assertIn(
            "vanilla_broken.json",
            terminal_output,
        )

        self.assertIn(
            "target_broken.json",
            terminal_output,
        )

        # ---------------------------------------------------------
        # Diagnostic log
        # ---------------------------------------------------------

        self.assertIn(
            "[vanilla reference] vanilla_broken.json:",
            log_contents,
        )

        self.assertIn(
            "[resource pack] target_broken.json:",
            log_contents,
        )

        # Ensure each issue was logged exactly once.
        self.assertEqual(
            log_contents.count(
                "[vanilla reference] vanilla_broken.json:",
            ),
            1,
        )

        self.assertEqual(
            log_contents.count(
                "[resource pack] target_broken.json:",
            ),
            1,
        )

        # ---------------------------------------------------------
        # Summary
        # ---------------------------------------------------------

        self.assertIn(
            "target_issues=1",
            log_contents,
        )

        self.assertIn(
            "vanilla_issues=1",
            log_contents,
        )


if __name__ == "__main__":
    unittest.main()
