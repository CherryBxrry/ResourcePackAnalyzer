"""Tests for resource-reference extraction."""

import tempfile
import unittest
from pathlib import Path

from resource_pack_analyzer.indexer import build_index
from tests.helpers.resource_packs import (
    write_animation_controller,
    write_entity,
    write_geometry,
    write_json,
    write_manifest,
    write_render_controller,
)


class TestReferenceExtraction(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        write_manifest(self.root)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_extracts_entity_geometry_bindings(self) -> None:
        write_entity(
            self.root,
            "minecraft:example",
            geometries={
                "default": "geometry.example",
            },
        )

        write_geometry(
            self.root,
            "geometry.example",
        )

        index = build_index(self.root)

        references = [
            reference
            for reference in index.references
            if reference.relationship == "geometry_binding"
        ]

        self.assertEqual(len(references), 1)

        reference = references[0]

        self.assertEqual(
            reference.target_identifier,
            "geometry.example",
        )

        self.assertEqual(
            reference.context,
            "default",
        )

        self.assertEqual(
            reference.json_path,
            (
                "minecraft:client_entity",
                "description",
                "geometry",
                "default",
            ),
        )

    def test_extracts_entity_animation_bindings(self) -> None:
        write_entity(
            self.root,
            "minecraft:example",
            animations={
                "walk": "animation.example",
            },
        )

        write_json(
            self.root,
            "animations/example.json",
            {
                "animations": {
                    "animation.example": {},
                },
            },
        )

        index = build_index(self.root)

        references = [
            reference
            for reference in index.references
            if reference.relationship == "animation_binding"
        ]

        self.assertEqual(len(references), 1)

        self.assertEqual(
            references[0].context,
            "walk",
        )

    def test_extracts_render_controller_bindings(self) -> None:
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
            "Geometry.default",
        )

        index = build_index(self.root)

        references = [
            reference
            for reference in index.references
            if reference.relationship == "render_controller_binding"
        ]

        self.assertEqual(len(references), 1)

        self.assertEqual(
            references[0].target_identifier,
            "controller.render.example",
        )

    def test_extracts_animation_controller_transitions(self) -> None:
        write_animation_controller(
            self.root,
            "controller.animation.example",
            {
                "default": {
                    "transitions": [
                        {
                            "walking": "query.is_moving",
                        },
                    ],
                },
                "walking": {},
            },
        )

        index = build_index(self.root)

        self.assertEqual(
            len(index.transitions),
            1,
        )

        transition = index.transitions[0]

        self.assertEqual(
            transition.source_state,
            "default",
        )

        self.assertEqual(
            transition.target_state,
            "walking",
        )

        self.assertEqual(
            transition.condition,
            "query.is_moving",
        )

        self.assertEqual(
            transition.json_path,
            (
                "animation_controllers",
                "controller.animation.example",
                "states",
                "default",
                "transitions",
                0,
                "walking",
            ),
        )

    def test_extracts_state_animation_aliases(self) -> None:
        write_animation_controller(
            self.root,
            "controller.animation.example",
            {
                "default": {
                    "animations": [
                        {
                            "walk": "query.is_moving",
                        },
                    ],
                },
            },
        )

        index = build_index(self.root)

        aliases = [
            reference
            for reference in index.references
            if reference.relationship == "state_animation_alias"
        ]

        self.assertEqual(len(aliases), 1)

        self.assertEqual(
            aliases[0].target_identifier,
            "walk",
        )

        self.assertEqual(
            aliases[0].condition,
            "query.is_moving",
        )

    def test_extracts_explicit_animation_condition_form(self) -> None:
        write_animation_controller(
            self.root,
            "controller.animation.example",
            {
                "default": {
                    "animations": [
                        {
                            "animation": "walk",
                            "condition": "query.is_moving",
                        },
                    ],
                },
            },
        )

        index = build_index(self.root)

        aliases = [
            reference
            for reference in index.references
            if reference.relationship == "state_animation_alias"
        ]

        self.assertEqual(len(aliases), 1)

        self.assertEqual(
            aliases[0].target_identifier,
            "walk",
        )

        self.assertEqual(
            aliases[0].condition,
            "query.is_moving",
        )

        self.assertEqual(
            aliases[0].json_path,
            (
                "animation_controllers",
                "controller.animation.example",
                "states",
                "default",
                "animations",
                0,
                "animation",
            ),
        )


if __name__ == "__main__":
    unittest.main()
