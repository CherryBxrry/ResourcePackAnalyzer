"""Tests for resource-pack indexing."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.indexer import (
    build_index,
    parse_document,
)

from resource_pack_analyzer.models import ResourcePackIndex

from tests.helpers.resource_packs import (
    write_animation_controller,
    write_entity,
    write_geometry,
    write_json,
    write_manifest,
    write_render_controller,
    write_text,
)


class TestResourcePackIndexer(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        write_manifest(self.root)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_indexes_resource_definitions(self) -> None:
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

        write_json(
            self.root,
            "animations/example.json",
            {
                "animations": {
                    "animation.example": {
                        "loop": True,
                    },
                },
            },
        )

        write_animation_controller(
            self.root,
            "controller.animation.example",
            {},
        )

        write_render_controller(
            self.root,
            "controller.render.example",
            "Geometry.default",
        )

        index = build_index(self.root)

        self.assertEqual(index.count("entity"), 1)
        self.assertEqual(index.count("geometry"), 1)
        self.assertEqual(index.count("animation"), 1)
        self.assertEqual(index.count("animation_controller"), 1)
        self.assertEqual(index.count("render_controller"), 1)

        self.assertEqual(index.parse_failures, 0)
        self.assertEqual(index.issues, [])

    def test_indexes_multiple_geometry_definitions(self) -> None:
        write_geometry(
            self.root,
            "geometry.first",
            "geometry.second",
        )

        index = build_index(self.root)

        self.assertEqual(
            index.count("geometry"),
            2,
        )

    def test_indexes_legacy_geometry(self) -> None:
        write_json(
            self.root,
            "models/legacy.json",
            {
                "geometry.legacy": {
                    "bones": [],
                },
            },
        )

        index = build_index(self.root)

        definition = index.find(
            "geometry",
            "geometry.legacy",
        )

        self.assertEqual(len(definition), 1)

        self.assertEqual(
            definition[0].json_path,
            ("geometry.legacy",),
        )

    def test_indexes_modern_and_legacy_geometry_in_same_document(self) -> None:
        write_json(
            self.root,
            "models/mixed.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.modern",
                        },
                        "bones": [],
                    },
                ],
                "geometry.legacy": {
                    "bones": [],
                },
            },
        )

        index = build_index(self.root)

        self.assertEqual(
            index.count("geometry"),
            2,
        )

    def test_indexes_jsonc_documents(self) -> None:
        write_text(
            self.root,
            "entity/jsonc.json",
            """
            {
                // Entity definition
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:jsonc"
                    }
                }
            }
            """,
        )

        index = build_index(self.root)

        self.assertEqual(
            len(index.find("entity", "minecraft:jsonc")),
            1,
        )

    def test_indexes_animation_level_molang(self) -> None:
        write_json(
            self.root,
            "animations/example.json",
            {
                "animations": {
                    "animation.example": {
                        "anim_time_update": "query.life_time",
                        "blend_weight": "query.is_baby",
                    },
                },
            },
        )

        index = build_index(self.root)

        expressions = {
            use.expression
            for use in index.molang_uses
        }

        self.assertIn("query.life_time", expressions)
        self.assertIn("query.is_baby", expressions)

    def test_indexes_animation_bone_channels(self) -> None:
        write_json(
            self.root,
            "animations/example.json",
            {
                "animations": {
                    "animation.example": {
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

        index = build_index(self.root)

        uses = [
            use
            for use in index.molang_uses
            if use.purpose == "animation_bone_rotation"
        ]

        self.assertEqual(len(uses), 1)

        self.assertEqual(
            uses[0].expression,
            "query.life_time",
        )

    def test_indexes_particle_effect_scripts(self) -> None:
        write_json(
            self.root,
            "animations/particles.json",
            {
                "animations": {
                    "animation.particles": {
                        "particle_effects": [
                            {
                                "effect": "minecraft:test",
                                "pre_effect_script": "query.life_time",
                            },
                        ],
                    },
                },
            },
        )

        index = build_index(self.root)

        uses = [
            use
            for use in index.molang_uses
            if use.purpose == "animation_particle_pre_effect_script"
        ]

        self.assertEqual(len(uses), 1)

        self.assertEqual(
            uses[0].expression,
            "query.life_time",
        )

    def test_indexes_entity_script_paths(self) -> None:
        write_entity(
            self.root,
            "minecraft:example",
            scripts={
                "pre_animation": [
                    "v.first = 1.0;",
                    "v.second = 2.0;",
                ],
            },
        )

        index = build_index(self.root)

        uses = [
            use
            for use in index.molang_uses
            if use.purpose == "entity_pre_animation"
        ]

        self.assertEqual(len(uses), 2)

        self.assertEqual(
            uses[0].json_paths,
            (
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    0,
                ),
            ),
        )

        self.assertEqual(
            uses[1].json_paths,
            (
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    1,
                ),
            ),
        )

    def test_tracks_subpacks(self) -> None:
        write_json(
            self.root,
            "subpacks/SP1/models/example.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.subpack",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        index = build_index(self.root)

        definition = index.find(
            "geometry",
            "geometry.subpack",
        )[0]

        self.assertEqual(
            definition.document.subpack,
            "SP1",
        )

    def test_tracks_parse_failures(self) -> None:
        write_text(
            self.root,
            "broken.json",
            "{ invalid json",
        )

        index = build_index(self.root)

        self.assertEqual(index.parse_failures, 1)

        self.assertTrue(
            any(
                issue.path == "broken.json"
                    for issue in index.issues
            ),
        )

    def test_accepts_array_root_json(self) -> None:
        write_json(
            self.root,
            "array.json",
            [
                "first",
                "second",
            ],
        )

        index = build_index(self.root)

        self.assertEqual(index.parse_failures, 0)

        self.assertTrue(
            any(
                document.relative_path == "array.json"
                    for document in index.documents
            ),
        )

    def test_parse_document_handles_utf8_bom(self) -> None:
        path = self.root / "bom.json"

        path.write_text(
            '\ufeff{"value": 1}',
            encoding="utf-8",
        )

        index = ResourcePackIndex(
            root=self.root.resolve(),
        )

        document = parse_document(
            index,
            path,
        )

        self.assertIsNotNone(document)
        self.assertEqual(document.data, {"value": 1})

    def test_definition_count_does_not_include_duplicate_groups(self) -> None:
        write_geometry(
            self.root,
            "geometry.first",
            "geometry.second",
        )

        index = build_index(self.root)

        self.assertEqual(
            index.count("geometry"),
            2,
        )

        self.assertEqual(
            index.duplicate_identifiers("geometry"),
            {},
        )


if __name__ == "__main__":
    unittest.main()
