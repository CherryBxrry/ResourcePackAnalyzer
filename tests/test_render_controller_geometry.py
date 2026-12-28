import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.analysis import (
    analyze_render_controller_geometry,
)
from resource_pack_analyzer.indexer import build_index
from resource_pack_analyzer.parsers.molang import (
    Identifier,
    MemberAccess,
)


class TestRenderControllerGeometryAnalysis(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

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

    def add_geometry(
        self,
        *identifiers: str,
        relative_path: str = "models/geometries.json",
    ) -> None:
        self.write_json(
            relative_path,
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": identifier,
                        },
                        "bones": [],
                    }
                    for identifier in identifiers
                ],
            },
        )

    def add_entity(
        self,
        identifier: str,
        geometries: dict[str, str],
        render_controllers: list[object],
        relative_path: str | None = None,
    ) -> None:
        if relative_path is None:
            filename = identifier.replace(":", "_")

            relative_path = f"entity/{filename}.json"

        self.write_json(
            relative_path,
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": identifier,
                        "geometry": geometries,
                        "render_controllers": render_controllers,
                    },
                },
            },
        )

    def add_controller(
        self,
        identifier: str,
        geometry_expression: str,
        arrays: dict | None = None,
        relative_path: str = "render_controllers/test.json",
    ) -> None:
        controller_data = {
            "geometry": geometry_expression,
        }

        if arrays is not None:
            controller_data["arrays"] = arrays

        self.write_json(
            relative_path,
            {
                "render_controllers": {
                    identifier: controller_data,
                },
            },
        )

    def analyse(self):
        index = build_index(self.root)

        return index, analyze_render_controller_geometry(index)

    # ------------------------------------------------------------------
    # Direct references
    # ------------------------------------------------------------------

    def test_resolves_direct_geometry_alias(self) -> None:
        self.add_geometry("geometry.example")

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.example",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.owner.identifier,
            "minecraft:example",
        )
        self.assertEqual(
            resolution.controller.identifier,
            "controller.render.example",
        )
        self.assertEqual(
            resolution.geometry_alias,
            "default",
        )
        self.assertEqual(
            resolution.target_identifier,
            "geometry.example",
        )
        self.assertIsNotNone(resolution.target_definition)
        self.assertIsNone(resolution.activation_condition)
        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(analysis.issues, ())

    # ------------------------------------------------------------------
    # Conditional expressions
    # ------------------------------------------------------------------

    def test_resolves_both_conditional_geometry_branches(self) -> None:
        self.add_geometry(
            "geometry.baby",
            "geometry.adult",
        )

        self.add_entity(
            "minecraft:example",
            {
                "baby": "geometry.baby",
                "adult": "geometry.adult",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "q.is_baby ? Geometry.baby : Geometry.adult",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 2)

        resolutions = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            set(resolutions),
            {"baby", "adult"},
        )

        self.assertEqual(
            resolutions["baby"].target_identifier,
            "geometry.baby",
        )

        self.assertEqual(
            resolutions["adult"].target_identifier,
            "geometry.adult",
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        baby_condition = resolutions["baby"].conditions[0]
        adult_condition = resolutions["adult"].conditions[0]

        self.assertTrue(baby_condition.expected)
        self.assertFalse(adult_condition.expected)

        self.assertEqual(
            baby_condition.expression,
            MemberAccess(
                base=Identifier(name="q"),
                property="is_baby",
            ),
        )

    def test_preserves_nested_branch_conditions(self) -> None:
        self.add_geometry(
            "geometry.baby",
            "geometry.snowy",
            "geometry.default",
        )

        self.add_entity(
            "minecraft:example",
            {
                "baby": "geometry.baby",
                "snowy": "geometry.snowy",
                "default": "geometry.default",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            (
                "q.is_baby ? Geometry.baby : "
                "q.is_snowy ? Geometry.snowy : Geometry.default"
            ),
        )

        _, analysis = self.analyse()

        resolutions = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertEqual(len(resolutions["baby"].conditions), 1)
        self.assertEqual(len(resolutions["snowy"].conditions), 2)
        self.assertEqual(len(resolutions["default"].conditions), 2)

        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["snowy"].conditions
            ],
            [False, True],
        )

        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["default"].conditions
            ],
            [False, False],
        )

    def test_resolves_sequential_conditional_return_geometry_branches(
        self,
    ) -> None:
        self.add_geometry(
            "geometry.first",
            "geometry.second",
            "geometry.third",
            "geometry.default",
        )

        self.add_entity(
            "minecraft:example",
            {
                "first": "geometry.first",
                "second": "geometry.second",
                "third": "geometry.third",
                "default": "geometry.default",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            (
                "v.first?{return Geometry.first;};"
                "v.second?{return Geometry.second;};"
                "v.third?{return Geometry.third;};"
                "return Geometry.default;"
            ),
        )

        _, analysis = self.analyse()

        self.assertEqual(
            len(analysis.issues),
            0,
        )

        self.assertEqual(
            len(analysis.resolutions),
            4,
        )

        resolutions = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            set(resolutions),
            {
                "first",
                "second",
                "third",
                "default",
            },
        )

        # All geometry bindings should resolve.
        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        # First branch:
        # v.first
        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["first"].conditions
            ],
            [True],
        )

        # Second branch:
        # !v.first && v.second
        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["second"].conditions
            ],
            [False, True],
        )

        # Third branch:
        # !v.first && !v.second && v.third
        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["third"].conditions
            ],
            [False, False, True],
        )

        # Default branch:
        # !v.first && !v.second && !v.third
        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["default"].conditions
            ],
            [False, False, False],
        )

    def test_resolves_nested_conditional_return_blocks(self) -> None:
        self.add_geometry(
            "geometry.baby_sheared",
            "geometry.baby",
            "geometry.adult",
        )

        self.add_entity(
            "minecraft:example",
            {
                "baby_sheared": "geometry.baby_sheared",
                "baby": "geometry.baby",
                "adult": "geometry.adult",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            (
                "q.is_baby?{"
                "q.is_sheared?{return Geometry.baby_sheared;};"
                "return Geometry.baby;"
                "};"
                "return Geometry.adult;"
            ),
        )

        _, analysis = self.analyse()

        self.assertEqual(
            len(analysis.issues),
            0,
        )

        resolutions = {
            resolution.geometry_alias: resolution
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            set(resolutions),
            {
                "baby_sheared",
                "baby",
                "adult",
            },
        )

        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["baby_sheared"].conditions
            ],
            [True, True],
        )

        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["baby"].conditions
            ],
            [True, False],
        )

        self.assertEqual(
            [
                condition.expected
                for condition in resolutions["adult"].conditions
            ],
            [False],
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

    # ------------------------------------------------------------------
    # Owner-specific resolution
    # ------------------------------------------------------------------

    def test_shared_controller_resolves_geometry_per_entity(self) -> None:
        self.add_geometry(
            "geometry.test_a",
            "geometry.test_b",
        )

        self.add_entity(
            "minecraft:test_a",
            {
                "default": "geometry.test_a",
            },
            [
                "controller.render.shared",
            ],
        )

        self.add_entity(
            "minecraft:test_b",
            {
                "default": "geometry.test_b",
            },
            [
                "controller.render.shared",
            ],
        )

        self.add_controller(
            "controller.render.shared",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 2)

        resolved_targets = {
            resolution.owner.identifier:
                resolution.target_identifier
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            resolved_targets,
            {
                "minecraft:test_a": "geometry.test_a",
                "minecraft:test_b": "geometry.test_b",
            },
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

    # ------------------------------------------------------------------
    # Geometry arrays
    # ------------------------------------------------------------------

    def test_expands_dynamic_geometry_array_indices(self) -> None:
        self.add_geometry(
            "geometry.default",
            "geometry.alternate",
            "geometry.special",
        )

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.default",
                "alternate": "geometry.alternate",
                "special": "geometry.special",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "array.models[q.variant]",
            arrays={
                "geometries": {
                    "array.models": [
                        "Geometry.default",
                        "Geometry.alternate",
                        "Geometry.special",
                    ],
                },
            },
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 3)

        resolved_indices = {
            resolution.geometry_alias:
                resolution.array_selections[0].selected_index
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            resolved_indices,
            {
                "default": 0,
                "alternate": 1,
                "special": 2,
            },
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )

        self.assertEqual(analysis.issues, ())

    def test_resolves_static_geometry_array_index(self) -> None:
        self.add_geometry(
            "geometry.default",
            "geometry.alternate",
            "geometry.special",
        )

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.default",
                "alternate": "geometry.alternate",
                "special": "geometry.special",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "array.models[1]",
            arrays={
                "geometries": {
                    "array.models": [
                        "Geometry.default",
                        "Geometry.alternate",
                        "Geometry.special",
                    ],
                },
            },
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.geometry_alias,
            "alternate",
        )
        self.assertEqual(
            resolution.array_selections[0].selected_index,
            1,
        )
        self.assertEqual(resolution.status, "resolved")

    def test_reports_missing_geometry_array(self) -> None:
        self.add_entity(
            "minecraft:example",
            {},
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "array.models[q.variant]",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)
        self.assertEqual(
            analysis.resolutions[0].status,
            "missing_array",
        )
        self.assertTrue(analysis.issues)

    def test_reports_invalid_static_array_index(self) -> None:
        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.default",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_geometry("geometry.default")

        self.add_controller(
            "controller.render.example",
            "array.models[5]",
            arrays={
                "geometries": {
                    "array.models": [
                        "Geometry.default",
                    ],
                },
            },
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)
        self.assertEqual(
            analysis.resolutions[0].status,
            "invalid_array_index",
        )

    # ------------------------------------------------------------------
    # Missing and duplicate references
    # ------------------------------------------------------------------

    def test_reports_missing_geometry_alias(self) -> None:
        self.add_geometry("geometry.default")

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.default",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.missing",
        )

        _, analysis = self.analyse()

        self.assertEqual(
            analysis.resolutions[0].status,
            "missing_alias",
        )

    def test_reports_missing_geometry_target(self) -> None:
        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.missing",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.target_identifier,
            "geometry.missing",
        )
        self.assertEqual(
            resolution.status,
            "missing_target",
        )

    def test_reports_duplicate_geometry_targets(self) -> None:
        self.add_geometry(
            "geometry.duplicate",
            relative_path="models/first.json",
        )

        self.add_geometry(
            "geometry.duplicate",
            relative_path="models/second.json",
        )

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.duplicate",
            },
            [
                "controller.render.example",
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(
            analysis.resolutions[0].status,
            "duplicate_target",
        )
        self.assertIsNone(
            analysis.resolutions[0].target_definition,
        )

    # ------------------------------------------------------------------
    # Subpack resolution
    # ------------------------------------------------------------------

    def test_prefers_subpack_geometry_over_base_geometry(self) -> None:
        self.add_geometry(
            "geometry.variant",
            relative_path="models/base.json",
        )

        self.add_geometry(
            "geometry.variant",
            relative_path="subpacks/SP1/models/variant.json",
        )

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.variant",
            },
            [
                "controller.render.example",
            ],
            relative_path="subpacks/SP1/entity/example.json",
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(
            resolution.target_definition.document.subpack,
            "SP1",
        )

    # ------------------------------------------------------------------
    # Unbound controllers and malformed expressions
    # ------------------------------------------------------------------

    def test_reports_unbound_render_controller(self) -> None:
        self.add_geometry("geometry.default")

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        self.assertIsNone(
            analysis.resolutions[0].owner,
        )
        self.assertEqual(
            analysis.resolutions[0].status,
            "unbound_controller",
        )

    def test_reports_invalid_geometry_expression(self) -> None:
        self.add_controller(
            "controller.render.example",
            "Geometry.default +",
        )

        _, analysis = self.analyse()

        self.assertEqual(analysis.resolutions, ())
        self.assertEqual(len(analysis.issues), 1)

        self.assertEqual(
            analysis.issues[0].controller.identifier,
            "controller.render.example",
        )

        self.assertIsNotNone(
            analysis.issues[0].position,
        )
        self.assertEqual(
            analysis.issues[0].expression,
            "Geometry.default +",
        )

    def test_preserves_render_controller_activation_condition(self) -> None:
        self.add_geometry("geometry.example")

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.example",
            },
            [
                {
                    "controller.render.example": "q.is_sheared",
                },
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(
            resolution.activation_condition,
            "q.is_sheared",
        )

        self.assertEqual(
            resolution.status,
            "resolved",
        )

    def test_preserves_multiple_controller_activation_conditions(self) -> None:
        self.add_geometry("geometry.example")

        self.add_entity(
            "minecraft:example",
            {
                "default": "geometry.example",
            },
            [
                {
                    "controller.render.example": "q.is_baby",
                },
                {
                    "controller.render.example": "q.is_snowy",
                },
            ],
        )

        self.add_controller(
            "controller.render.example",
            "Geometry.default",
        )

        _, analysis = self.analyse()

        self.assertEqual(len(analysis.resolutions), 2)

        conditions = {
            resolution.activation_condition
            for resolution in analysis.resolutions
        }

        self.assertEqual(
            conditions,
            {
                "q.is_baby",
                "q.is_snowy",
            },
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in analysis.resolutions
            ),
        )


if __name__ == "__main__":
    unittest.main()
