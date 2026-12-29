"""Tests for JSON report serialization."""

import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.inspection import (
    inspect_resource_pack,
)
from resource_pack_analyzer.reporting import (
    inspection_to_dict,
    write_json_report,
)

from tests.helpers.resource_packs import (
    write_entity,
    write_geometry,
    write_manifest,
    write_render_controller,
)


class TestJSONReporting(unittest.TestCase):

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
            scripts={
                "pre_animation": [
                    "v.value = query.life_time;",
                ],
            },
        )

        write_render_controller(
            self.target_root,
            "controller.render.example",
            "Geometry.default",
        )

        self.result = inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_serializes_schema_version(self) -> None:
        report = inspection_to_dict(self.result)

        self.assertEqual(
            report["schema_version"],
            "2.0",
        )

    def test_serializes_target_metadata(self) -> None:
        report = inspection_to_dict(self.result)

        resource_pack = report["resource_pack"]

        self.assertEqual(
            resource_pack["root"],
            str(self.target_root.resolve()),
        )

        self.assertEqual(
            resource_pack["parse_failures"],
            0,
        )

        self.assertEqual(
            resource_pack["parsed_json_files"],
            4,
        )

    def test_serializes_vanilla_metadata(self) -> None:
        report = inspection_to_dict(self.result)

        vanilla = report["vanilla_resource_pack"]

        self.assertEqual(
            vanilla["root"],
            str(self.vanilla_root.resolve()),
        )

        self.assertEqual(
            vanilla["min_engine_version"],
            [1, 20, 0],
        )

    def test_serializes_resource_definitions(self) -> None:
        report = inspection_to_dict(self.result)

        identifiers = {
            definition["identifier"]
            for definition in report["definitions"]
        }

        self.assertIn(
            "minecraft:example",
            identifiers,
        )

        self.assertIn(
            "geometry.example",
            identifiers,
        )

        self.assertIn(
            "controller.render.example",
            identifiers,
        )

    def test_serializes_reference_source_paths(self) -> None:
        report = inspection_to_dict(self.result)

        geometry_references = [
            reference
            for reference in report["references"]
            if reference["relationship"] == "geometry_binding"
        ]

        self.assertEqual(
            len(geometry_references),
            1,
        )

        self.assertEqual(
            geometry_references[0]["json_path"],
            [
                "minecraft:client_entity",
                "description",
                "geometry",
                "default",
            ],
        )

    def test_serializes_molang_source_locations(self) -> None:
        report = inspection_to_dict(self.result)

        uses = [
            use
            for use in report["molang_uses"]
            if use["expression"] == "v.value = query.life_time;"
        ]

        self.assertEqual(
            len(uses),
            1,
        )

        self.assertEqual(
            uses[0]["source_locations"],
            [
                {
                    "source_file": "entity/minecraft_example.json",
                    "subpack": None,
                    "json_path": [
                        "minecraft:client_entity",
                        "description",
                        "scripts",
                        "pre_animation",
                        0,
                    ],
                },
            ],
        )

    def test_serializes_geometry_locations(self) -> None:
        report = inspection_to_dict(self.result)

        resolutions = report["analyses"][
            "render_controller_geometry"
        ]["resolutions"]

        self.assertEqual(
            len(resolutions),
            1,
        )

        resolution = resolutions[0]

        self.assertEqual(
            resolution["geometry_expression_location"]["json_path"],
            [
                "render_controllers",
                "controller.render.example",
                "geometry",
            ],
        )

        self.assertEqual(
            resolution["owner_geometry_binding_location"]["json_path"],
            [
                "minecraft:client_entity",
                "description",
                "geometry",
                "default",
            ],
        )

    def test_serializes_validation_summary(self) -> None:
        report = inspection_to_dict(self.result)

        validation = report["analyses"]["molang_validation"]

        # One entity script expression and one geometry expression.
        self.assertEqual(
            validation["total_occurrences"],
            2,
        )

        self.assertEqual(
            validation["parser_rejected_unique_expressions"],
            0,
        )

        self.assertEqual(
            validation["failed_occurrences"],
            0,
        )

    def test_serializes_independent_vanilla_molang_results(self) -> None:
        report = inspection_to_dict(self.result)

        self.assertEqual(
            report["vanilla_molang_uses"],
            [],
        )

        vanilla_validation = report["analyses"][
            "vanilla_molang_validation"
        ]

        self.assertEqual(
            vanilla_validation["total_occurrences"],
            0,
        )

    def test_writes_report_and_creates_parent_directories(self) -> None:
        output_path = (
            self.root
            / "output"
            / "reports"
            / "analysis.json"
        )

        written_path = write_json_report(
            self.result,
            output_path,
        )

        self.assertEqual(
            written_path,
            output_path,
        )

        self.assertTrue(
            output_path.is_file(),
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

    def test_does_not_leave_temporary_report_files(self) -> None:
        output_path = self.root / "report.json"

        write_json_report(
            self.result,
            output_path,
        )

        temporary_files = list(
            self.root.glob(".report.json.*.tmp"),
        )

        self.assertEqual(
            temporary_files,
            [],
        )

    def test_serializes_target_and_vanilla_issues_separately(self) -> None:
        (self.target_root / "broken.json").write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        (self.vanilla_root / "broken.json").write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        result = inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
        )

        report = inspection_to_dict(result)

        self.assertTrue(report["issues"])
        self.assertTrue(report["vanilla_issues"])

        self.assertTrue(
            any(
                issue["source_file"] == "broken.json"
                    for issue in report["issues"]
            ),
        )

        self.assertTrue(
            any(
                issue["source_file"] == "broken.json"
                    for issue in report["vanilla_issues"]
            ),
        )


if __name__ == "__main__":
    unittest.main()
