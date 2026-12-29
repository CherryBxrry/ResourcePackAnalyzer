"""Tests for complete resource-pack inspection."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.inspection import (
    inspect_resource_pack,
)

from tests.helpers.resource_packs import (
    write_entity,
    write_geometry,
    write_manifest,
    write_render_controller,
)


class TestResourcePackInspection(unittest.TestCase):

    def setUp(self) -> None:
        self.target_temp = tempfile.TemporaryDirectory()
        self.vanilla_temp = tempfile.TemporaryDirectory()

        self.target_root = Path(self.target_temp.name)
        self.vanilla_root = Path(self.vanilla_temp.name)

        write_manifest(self.target_root)
        write_manifest(self.vanilla_root)

    def tearDown(self) -> None:
        self.target_temp.cleanup()
        self.vanilla_temp.cleanup()

    def test_inspects_both_resource_packs(self) -> None:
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

        result = inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
        )

        self.assertEqual(
            result.index.count("entity"),
            1,
        )

        self.assertEqual(
            result.index.count("geometry"),
            1,
        )

        self.assertIsNot(
            result.index,
            result.vanilla.index,
        )

    def test_inspection_contains_both_molang_validations(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
            scripts={
                "pre_animation": [
                    "v.value = query.life_time;",
                ],
            },
        )

        result = inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
        )

        self.assertEqual(
            result.molang_validation.total_occurrences,
            1,
        )

        self.assertEqual(
            result.vanilla_molang_validation.total_occurrences,
            0,
        )

    def test_inspection_uses_vanilla_for_geometry_fallback(self) -> None:
        write_geometry(
            self.vanilla_root,
            "geometry.vanilla",
        )

        write_entity(
            self.target_root,
            "minecraft:example",
            geometries={
                "default": "geometry.vanilla",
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

        result = inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
        )

        self.assertEqual(
            len(result.geometry_analysis.resolutions),
            1,
        )

        resolution = result.geometry_analysis.resolutions[0]

        self.assertEqual(
            resolution.status,
            "resolved",
        )

        self.assertEqual(
            resolution.target_source,
            "vanilla",
        )

    def test_reports_progress_stages(self) -> None:
        stages = []

        def callback(
            stage: str,
            current: int,
            total: int | None,
        ) -> None:
            stages.append(
                (stage, current, total),
            )

        inspect_resource_pack(
            self.target_root,
            self.vanilla_root,
            progress_callback=callback,
        )

        stage_names = {
            stage
            for stage, _, _ in stages
        }

        self.assertIn(
            "Loading vanilla resource pack",
            stage_names,
        )

        self.assertIn(
            "Parsing and indexing documents",
            stage_names,
        )

        self.assertIn(
            "Resolving resource references",
            stage_names,
        )

        self.assertIn(
            "Validating Molang expressions",
            stage_names,
        )

        self.assertIn(
            "Analysing render-controller geometry",
            stage_names,
        )


if __name__ == "__main__":
    unittest.main()
