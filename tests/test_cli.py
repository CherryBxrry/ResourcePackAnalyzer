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


class TestResourcePackCli(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.log_temp_dir = tempfile.TemporaryDirectory()

        self.create_resource_pack()

    def tearDown(self) -> None:

        logger = logging.getLogger(
            "resource_pack_analyzer",
        )

        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

        self.temp_dir.cleanup()
        self.log_temp_dir.cleanup()

    def write_json(
        self,
        relative_path: str,
        data: dict,
    ) -> None:
        path = self.root / relative_path

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file)

    def create_resource_pack(self) -> None:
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

    def test_print_inspection_includes_geometry_summary(self) -> None:
        result = inspect_resource_pack(self.root)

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


if __name__ == "__main__":
    unittest.main()
