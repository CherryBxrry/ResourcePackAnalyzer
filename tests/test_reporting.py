import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.inspection import inspect_resource_pack
from resource_pack_analyzer.reporting import (
    inspection_to_dict,
    write_json_report,
)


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


class TestJSONReporting(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.vanilla_temp_dir = tempfile.TemporaryDirectory()
        self.vanilla_root = Path(self.vanilla_temp_dir.name)

        self.create_resource_pack()
        self.create_vanilla_resource_pack()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()
        self.vanilla_temp_dir.cleanup()

    # ------------------------------------------------------------------
    # Resource-pack fixture
    # ------------------------------------------------------------------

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

    # ------------------------------------------------------------------
    # Serialization tests
    # ------------------------------------------------------------------

    def test_serializes_complete_inspection_results(self) -> None:
        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

        report = inspection_to_dict(result)

        # ---------------------------------------------------------
        # Metadata
        # ---------------------------------------------------------

        self.assertEqual(
            report["schema_version"],
            "1.1",
        )

        self.assertIn(
            "generated_at",
            report,
        )

        self.assertEqual(
            report["resource_pack"]["discovered_json_files"],
            4,
        )

        self.assertEqual(
            report["resource_pack"]["parsed_json_files"],
            4,
        )

        # ---------------------------------------------------------
        # Vanilla resource-pack metadata
        # ---------------------------------------------------------

        self.assertIn(
            "vanilla_resource_pack",
            report,
        )

        vanilla_report = report["vanilla_resource_pack"]

        self.assertEqual(
            vanilla_report["root"],
            str(self.vanilla_root.resolve()),
        )

        self.assertEqual(
            vanilla_report["min_engine_version"],
            [1, 20, 0],
        )

        self.assertEqual(
            vanilla_report["discovered_json_files"],
            1,
        )

        self.assertEqual(
            vanilla_report["parsed_json_files"],
            1,
        )

        self.assertEqual(
            vanilla_report["parse_failures"],
            0,
        )

        self.assertEqual(
            vanilla_report["indexing_issues"],
            0,
        )

        self.assertEqual(
            report["vanilla_issues"],
            [],
        )

        # ---------------------------------------------------------
        # Definition summary
        # ---------------------------------------------------------

        self.assertEqual(
            report["summary"]["vanilla_indexing_issues"],
            0,
        )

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

        self.assertEqual(
            baby_resolution["geometry_expression_location"],
            {
                "source_file": "render_controllers/example.json",
                "subpack": None,
                "json_path": [
                    "render_controllers",
                    "controller.render.example",
                    "geometry",
                ],
            },
        )

        self.assertEqual(
            baby_resolution["owner_geometry_binding_location"],
            {
                "source_file": "entity/example.json",
                "subpack": None,
                "json_path": [
                    "minecraft:client_entity",
                    "description",
                    "geometry",
                    "baby",
                ],
            },
        )

    # ------------------------------------------------------------------
    # File-writing tests
    # ------------------------------------------------------------------

    def test_writes_json_report_and_creates_parent_directories(
        self,
    ) -> None:
        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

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
            "1.1",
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

        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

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

    def test_serializes_target_and_vanilla_indexing_issues(
        self,
    ) -> None:
        # Create a structural indexing issue in the target pack.
        self.write_json(
            "invalid_structure.json",
            {
                "minecraft:geometry": {},
            },
        )

        # Create a JSON parsing issue in the vanilla pack.
        vanilla_broken_file = self.vanilla_root / "broken.json"

        vanilla_broken_file.write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

        report = inspection_to_dict(result)

        # ---------------------------------------------------------
        # Target resource-pack issues
        # ---------------------------------------------------------

        self.assertEqual(
            report["summary"]["indexing_issues"],
            1,
        )

        self.assertEqual(
            len(report["issues"]),
            1,
        )

        self.assertEqual(
            report["issues"][0]["source_file"],
            "invalid_structure.json",
        )

        # ---------------------------------------------------------
        # Vanilla resource-pack issues
        # ---------------------------------------------------------

        vanilla_report = report["vanilla_resource_pack"]

        self.assertEqual(
            vanilla_report["parse_failures"],
            1,
        )

        self.assertEqual(
            vanilla_report["indexing_issues"],
            1,
        )

        self.assertEqual(
            report["summary"]["vanilla_indexing_issues"],
            1,
        )

        self.assertEqual(
            len(report["vanilla_issues"]),
            1,
        )

        self.assertEqual(
            report["vanilla_issues"][0]["source_file"],
            "broken.json",
        )

        # ---------------------------------------------------------
        # Ensure the two sources remain separate
        # ---------------------------------------------------------

        self.assertNotEqual(
            report["issues"][0]["source_file"],
            report["vanilla_issues"][0]["source_file"],
        )

    def test_serializes_animation_molang_context(self) -> None:
        self.write_json(
            "animations/report_test.json",
            {
                "animations": {
                    "animation.test.report": {
                        "bones": {
                            "head": {
                                "rotation": [
                                    "query.life_time",
                                    0,
                                    0,
                                ],
                            },
                        },
                    },
                },
            },
        )

        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

        report = inspection_to_dict(result)

        uses = [
            use
            for use in report["molang_uses"]
            if (
                    use["purpose"] == "animation_bone_rotation"
                    and use["source"]["identifier"]
                    == "animation.test.report"
            )
        ]

        self.assertEqual(len(uses), 1)

        self.assertEqual(
            uses[0]["expression"],
            "query.life_time",
        )

        self.assertEqual(
            uses[0]["context"],
            "bones.head.rotation[0]",
        )

        self.assertEqual(
            uses[0]["source"]["kind"],
            "animation",
        )

        self.assertEqual(
            uses[0]["source_locations"],
            [
                {
                    "source_file": "animations/report_test.json",
                    "subpack": None,
                    "json_path": [
                        "animations",
                        "animation.test.report",
                        "bones",
                        "head",
                        "rotation",
                        0,
                    ],
                    "purpose": "animation_bone_rotation",
                    "context": "bones.head.rotation[0]",
                },
            ],
        )

    def test_serializes_molang_validation_results(self) -> None:
        expression = "query.life_time +"

        self.write_json(
            "animations/validation_test.json",
            {
                "animations": {
                    "animation.test.validation": {
                        "anim_time_update": expression,
                        "blend_weight": expression,
                        "bones": {},
                    },
                },
            },
        )

        result = inspect_resource_pack(
            self.root,
            self.vanilla_root,
        )

        report = inspection_to_dict(result)

        validation = report["analyses"]["molang_validation"]

        # ---------------------------------------------------------
        # Counts
        # ---------------------------------------------------------

        self.assertGreaterEqual(
            validation["total_occurrences"],
            2,
        )

        self.assertGreaterEqual(
            validation["unique_expressions"],
            1,
        )

        # ---------------------------------------------------------
        # Failure grouping
        # ---------------------------------------------------------

        failures = [
            failure
            for failure in validation["failures"]
            if failure["expression"] == expression
        ]

        self.assertEqual(len(failures), 1)

        failure = failures[0]

        self.assertEqual(
            failure["status"],
            "parser_rejected",
        )

        self.assertEqual(
            failure["classification"],
            "unsupported_or_malformed",
        )

        self.assertEqual(
            failure["occurrence_count"],
            2,
        )

        self.assertIn(
            "animation_anim_time_update",
            failure["purpose_counts"],
        )

        self.assertIn(
            "animation_blend_weight",
            failure["purpose_counts"],
        )

        self.assertEqual(
            len(failure["source_locations"]),
            2,
        )

        failure_paths = {
            tuple(location["json_path"])
            for location in failure["source_locations"]
        }

        self.assertEqual(
            failure_paths,
            {
                (
                    "animations",
                    "animation.test.validation",
                    "anim_time_update",
                ),
                (
                    "animations",
                    "animation.test.validation",
                    "blend_weight",
                ),
            },
        )

        # ---------------------------------------------------------
        # Vanilla validation remains independent
        # ---------------------------------------------------------

        vanilla_validation = report["analyses"][
            "vanilla_molang_validation"
        ]

        self.assertEqual(
            vanilla_validation["total_occurrences"],
            0,
        )

        self.assertEqual(
            vanilla_validation["unique_expressions"],
            0,
        )


if __name__ == "__main__":
    unittest.main()
