"""Tests for render-controller geometry analysis."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.analysis import (
    analyze_render_controller_geometry,
)

from resource_pack_analyzer.indexer import build_index

from tests.helpers.resource_packs import (
    write_entity,
    write_geometry,
    write_manifest,
    write_render_controller,
)


class TestGeometryAnalysis(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        write_manifest(self.root)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def analyse(self):
        index = build_index(self.root)

        result = analyze_render_controller_geometry(index)

        return index, result

    def test_resolves_direct_geometry_alias(self) -> None:
        write_geometry(
            self.root,
            "geometry.example",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "default": "geometry.example",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.geometry_alias,
            "default",
        )

        self.assertEqual(
            resolution.target_identifier,
            "geometry.example",
        )

        self.assertEqual(
            resolution.status,
            "resolved",
        )

        self.assertEqual(analysis.issues, ())

    def test_resolves_both_conditional_branches(self) -> None:
        write_geometry(
            self.root,
            "geometry.baby",
            "geometry.adult",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "baby": "geometry.baby",
                "adult": "geometry.adult",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "query.is_baby ? Geometry.baby : Geometry.adult",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 2)

        by_alias = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            set(by_alias),
            {"baby", "adult"},
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        self.assertTrue(
            by_alias["baby"].conditions[0].expected,
        )

        self.assertFalse(
            by_alias["adult"].conditions[0].expected,
        )

    def test_resolves_sequential_conditional_returns(self) -> None:
        write_geometry(
            self.root,
            "geometry.first",
            "geometry.default",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "first": "geometry.first",
                "default": "geometry.default",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            (
                "v.first?{return Geometry.first;};"
                "return Geometry.default;"
            ),
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.issues), 0)

        self.assertEqual(
            len(analysis.resolutions),
            2,
        )

        by_alias = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        self.assertEqual(
            [condition.expected for condition in by_alias["first"].conditions],
            [True],
        )

        self.assertEqual(
            [condition.expected for condition in by_alias["default"].conditions],
            [False],
        )

    def test_expands_dynamic_geometry_array_indices(self) -> None:
        write_geometry(
            self.root,
            "geometry.first",
            "geometry.second",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "first": "geometry.first",
                "second": "geometry.second",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "array.geometry[query.variant]",
            arrays={
                "geometries": {
                    "array.geometry": [
                        "Geometry.first",
                        "Geometry.second",
                    ],
                },
            },
        )

        _, analysis = self.analyse()

        self.assertEqual(
            len(analysis.resolutions),
            2,
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        selected_indices = {
            resolution.array_selections[0].selected_index
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            selected_indices,
            {0, 1},
        )

    def test_resolves_static_geometry_array_index(self) -> None:
        write_geometry(
            self.root,
            "geometry.first",
            "geometry.second",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "first": "geometry.first",
                "second": "geometry.second",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "array.geometry[1]",
            arrays={
                "geometries": {
                    "array.geometry": [
                        "Geometry.first",
                        "Geometry.second",
                    ],
                },
            },
        )

        _, analysis = self.analyse()

        self.assertEqual(
            len(analysis.resolutions),
            1,
        )

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.geometry_alias,
            "second",
        )

        self.assertEqual(
            resolution.array_selections[0].selected_index,
            1,
        )

    def test_reports_missing_geometry_alias(self) -> None:
        write_geometry(
            self.root,
            "geometry.example",
        )

        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "default": "geometry.example",
            },
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "Geometry.missing",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        self.assertEqual(
            analysis.resolutions[0].status,
            "missing_alias",
        )

    def test_reports_invalid_geometry_expression(self) -> None:
        write_entity(
            self.root,
            "minecraft:example",
            render_controllers=[
                "controller.render.example",
            ],
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "Geometry.default +",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 0)
        self.assertEqual(len(analysis.issues), 1)

    def test_reports_unbound_controller(self) -> None:
        write_render_controller(
            self.root,
            "controller.render.unused",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        self.assertEqual(
            analysis.resolutions[0].status,
            "unbound_controller",
        )


if __name__ == "__main__":
    unittest.main()
