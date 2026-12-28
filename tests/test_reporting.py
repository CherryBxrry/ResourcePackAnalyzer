import json
import tempfile
import unittest

from pathlib import Path
from typing import Any

from resource_pack_analyzer.inspection import inspect_resource_pack
from resource_pack_analyzer.reporting import (
    inspection_to_dict,
    write_json_report,
)


class TestJSONReporting(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.create_resource_pack()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    # ------------------------------------------------------------------
    # Resource-pack fixture
    # ------------------------------------------------------------------

    def write_json(
        self,
        relative_path: str,
        data: Any,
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
                                "controller.render.example": (
                                    "q.is_sheared"
                                ),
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

    # ------------------------------------------------------------------
    # Serialization tests
    # ------------------------------------------------------------------

    def test_serializes_complete_inspection_results(self) -> None:
        result = inspect_resource_pack(self.root)

        report = inspection_to_dict(result)

        # ---------------------------------------------------------
        # Metadata
        # ---------------------------------------------------------

        self.assertEqual(
            report["schema_version"],
            "1.0",
        )

        self.assertIn(
            "generated_at",
            report,
        )

        self.assertEqual(
            report["resource_pack"]["discovered_json_files"],
            3,
        )

        self.assertEqual(
            report["resource_pack"]["parsed_json_files"],
            3,
        )

        # ---------------------------------------------------------
        # Definition summary
        # ---------------------------------------------------------

        self.assertEqual(
            report["summary"]["definitions_by_kind"],
            {
                "entity": 1,
                "geometry": 2,
                "render_controller": 1,
            },
        )

        self.assertEqual(
            report["summary"]["total_definitions"],
            4,
        )

        self.assertEqual(
            len(report["definitions"]),
            4,
        )

        # ---------------------------------------------------------
        # Geometry analysis
        # ---------------------------------------------------------

        geometry_analysis = report["analyses"][
            "render_controller_geometry"
        ]

        resolutions = geometry_analysis["resolutions"]

        self.assertEqual(
            len(resolutions),
            2,
        )

        resolutions_by_alias = {
            resolution["geometry_alias"]: resolution
            for resolution in resolutions
        }

        baby_resolution = resolutions_by_alias["baby"]
        default_resolution = resolutions_by_alias["default"]

        self.assertEqual(
            baby_resolution["status"],
            "resolved",
        )

        self.assertEqual(
            baby_resolution["target_identifier"],
            "geometry.baby",
        )

        self.assertEqual(
            baby_resolution["activation_condition"],
            "q.is_sheared",
        )

        self.assertEqual(
            baby_resolution["target_definition"]["source_file"],
            "models/example.json",
        )

        self.assertEqual(
            baby_resolution["branch_conditions"],
            [
                {
                    "expression": "q.is_baby",
                    "expected": True,
                },
            ],
        )

        self.assertEqual(
            default_resolution["status"],
            "resolved",
        )

        self.assertEqual(
            default_resolution["target_identifier"],
            "geometry.default",
        )

        self.assertEqual(
            default_resolution["branch_conditions"],
            [
                {
                    "expression": "q.is_baby",
                    "expected": False,
                },
            ],
        )

    # ------------------------------------------------------------------
    # File-writing tests
    # ------------------------------------------------------------------

    def test_writes_json_report_and_creates_parent_directories(
        self,
    ) -> None:
        result = inspect_resource_pack(self.root)

        output_path = (
            Path(self.temp_dir.name)
            / "output"
            / "reports"
            / "analysis.json"
        )

        written_path = write_json_report(
            result,
            output_path,
        )

        self.assertEqual(
            written_path,
            output_path,
        )

        self.assertTrue(
            output_path.exists(),
        )

        report = json.loads(
            output_path.read_text(
                encoding="utf-8",
            ),
        )

        self.assertEqual(
            report["schema_version"],
            "1.0",
        )

        self.assertEqual(
            len(report["analyses"]["render_controller_geometry"]["resolutions"]),
            2,
        )

        self.assertEqual(
            list(output_path.parent.glob("*.tmp")),
            [],
        )

    def test_serializes_sequential_return_geometry_conditions(
        self,
    ) -> None:
        self.write_json(
            "render_controllers/example.json",
            {
                "render_controllers": {
                    "controller.render.example": {
                        "geometry": (
                            "q.is_baby?{return Geometry.baby;};"
                            "return Geometry.default;"
                        ),
                    },
                },
            },
        )

        result = inspect_resource_pack(self.root)

        report = inspection_to_dict(result)

        resolutions = report["analyses"][
            "render_controller_geometry"
        ]["resolutions"]

        resolutions_by_alias = {
            resolution["geometry_alias"]: resolution
            for resolution in resolutions
        }

        self.assertEqual(
            set(resolutions_by_alias),
            {
                "baby",
                "default",
            },
        )

        self.assertEqual(
            resolutions_by_alias["baby"]["branch_conditions"],
            [
                {
                    "expression": "q.is_baby",
                    "expected": True,
                },
            ],
        )

        self.assertEqual(
            resolutions_by_alias["default"]["branch_conditions"],
            [
                {
                    "expression": "q.is_baby",
                    "expected": False,
                },
            ],
        )


if __name__ == "__main__":
    unittest.main()
