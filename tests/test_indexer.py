import json
import tempfile
import unittest

from pathlib import Path
from typing import Any

from resource_pack_analyzer.indexer import build_index


class TestResourcePackIndexer(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_json(self, relative_path: str, data: Any) -> None:
        path = self.root / relative_path

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file)

    def create_resource_pack(self) -> None:
        self.write_json(
            "entity/test.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:test",
                        "geometry": {
                            "default": "geometry.test",
                        },
                        "animations": {
                            "walk": "animation.test.walk",
                            "walk_controller": "controller.animation.test",
                        },
                        "render_controllers": [
                            "controller.render.test",
                        ],
                    },
                },
            },
        )

        self.write_json(
            "models/entity/test.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.test",
                        },
                        "bones": [],
                    },
                    {
                        "description": {
                            "identifier": "geometry.test.alternate",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        self.write_json(
            "animations/test.json",
            {
                "animations": {
                    "animation.test.walk": {
                        "loop": True,
                        "bones": {},
                    },
                },
            },
        )

        self.write_json(
            "animation_controllers/test.json",
            {
                "animation_controllers": {
                    "controller.animation.test": {
                        "initial_state": "default",
                        "states": {
                            "default": {
                                "transitions": [
                                    {
                                        "moving": "q.modified_move_speed > 0.01",
                                    },
                                ],
                            },
                            "moving": {
                                "animations": [
                                    {
                                        "animation": "walk",
                                        "condition": "q.is_on_ground",
                                    },
                                ],
                            },
                        },
                    },
                },
            },
        )

        self.write_json(
            "render_controllers/test.json",
            {
                "render_controllers": {
                    "controller.render.test": {
                        "geometry": "Geometry.default",
                    },
                },
            },
        )

    def test_indexes_resource_definitions(self) -> None:
        self.create_resource_pack()

        index = build_index(self.root)

        self.assertEqual(index.count("entity"), 1)
        self.assertEqual(index.count("geometry"), 2)
        self.assertEqual(index.count("animation"), 1)

        self.assertEqual(index.count("animation_controller"), 1)
        self.assertEqual(index.count("render_controller"), 1)

    def test_resolves_direct_references(self) -> None:
        self.create_resource_pack()

        index = build_index(self.root)

        geometry_references = [
            reference
            for reference in index.references
            if reference.relationship == "geometry_binding"
        ]

        animation_references = [
            reference
            for reference in index.references
            if reference.relationship == "animation_binding"
        ]

        render_controller_references = [
            reference
            for reference in index.references
            if reference.relationship == "render_controller_binding"
        ]

        self.assertEqual(
            [reference.status for reference in geometry_references],
            ["resolved"],
        )

        self.assertEqual(
            [reference.status for reference in animation_references],
            ["resolved", "resolved"],
        )

        self.assertEqual(
            [reference.status for reference in render_controller_references],
            ["resolved"],
        )

    def test_indexes_controller_transitions(self) -> None:
        self.create_resource_pack()

        index = build_index(self.root)

        self.assertEqual(len(index.transitions), 1)

        transition = index.transitions[0]

        self.assertEqual(transition.source_state, "default")
        self.assertEqual(transition.target_state, "moving")

        self.assertEqual(
            transition.condition,
            "q.modified_move_speed > 0.01",
        )

    def test_animation_alias_resolves_in_entity_context(self) -> None:
        self.create_resource_pack()

        index = build_index(self.root)

        aliases = [
            reference
            for reference in index.references
            if reference.relationship == "state_animation_alias"
        ]

        self.assertEqual(len(aliases), 1)
        self.assertEqual(aliases[0].target_identifier, "walk")
        self.assertEqual(aliases[0].status, "contextual")
        self.assertEqual(aliases[0].condition, "q.is_on_ground")

        resolutions = index.animation_alias_resolutions

        self.assertEqual(len(resolutions), 1)

        resolution = resolutions[0]

        self.assertEqual(
            resolution.owner.identifier,
            "minecraft:test",
        )
        self.assertEqual(
            resolution.controller.identifier,
            "controller.animation.test",
        )
        self.assertEqual(resolution.state_name, "moving")
        self.assertEqual(resolution.alias, "walk")
        self.assertEqual(
            resolution.target_identifier,
            "animation.test.walk",
        )
        self.assertEqual(resolution.target_kind, "animation")
        self.assertEqual(resolution.condition, "q.is_on_ground")
        self.assertEqual(resolution.status, "resolved")

    def test_subpack_is_recorded(self) -> None:
        self.write_json(
            "subpacks/SP1/models/entity/test.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.test.subpack",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        index = build_index(self.root)

        subpacks = {
            document.subpack
            for document in index.documents
        }

        self.assertIn("SP1", subpacks)

    def test_tracks_discovered_files_and_parse_failures(self) -> None:
        self.write_json(
            "valid.json",
            {
                "animations": {
                    "animation.test.walk": {
                        "loop": True,
                    },
                },
            },
        )

        self.write_json(
            "invalid_structure.json",
            {
                "minecraft:geometry": {},
            },
        )

        (self.root / "broken.json").write_text(
            "{ invalid json",
            encoding="utf-8",
        )

        index = build_index(self.root)

        self.assertEqual(index.discovered_files, 3)
        self.assertEqual(len(index.documents), 2)
        self.assertEqual(index.parse_failures, 1)

        # One JSON parsing failure and one geometry structure issue.
        self.assertEqual(len(index.issues), 2)

    def test_shared_controller_resolves_alias_per_entity(self) -> None:
        self.write_json(
            "entity/test_a.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:test_a",
                        "animations": {
                            "walk": "animation.test_a.walk",
                            "controller": "controller.animation.shared",
                        },
                    },
                },
            },
        )

        self.write_json(
            "entity/test_b.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:test_b",
                        "animations": {
                            "walk": "animation.test_b.walk",
                            "controller": "controller.animation.shared",
                        },
                    },
                },
            },
        )

        self.write_json(
            "animations/shared.json",
            {
                "animations": {
                    "animation.test_a.walk": {},
                    "animation.test_b.walk": {},
                },
            },
        )

        self.write_json(
            "animation_controllers/shared.json",
            {
                "animation_controllers": {
                    "controller.animation.shared": {
                        "initial_state": "moving",
                        "states": {
                            "moving": {
                                "animations": [
                                    "walk",
                                ],
                            },
                        },
                    },
                },
            },
        )

        index = build_index(self.root)

        resolutions = [
            resolution
            for resolution in index.animation_alias_resolutions
            if (
                    resolution.controller.identifier
                    == "controller.animation.shared"
                    and resolution.alias == "walk"
            )
        ]

        self.assertEqual(len(resolutions), 2)

        resolved_targets = {
            resolution.owner.identifier:
                resolution.target_identifier
            for resolution in resolutions
        }

        self.assertEqual(
            resolved_targets,
            {
                "minecraft:test_a": "animation.test_a.walk",
                "minecraft:test_b": "animation.test_b.walk",
            },
        )

        self.assertTrue(
            all(
                resolution.status == "resolved"
                    for resolution in resolutions
            ),
        )

    def test_build_index_reports_progress(self) -> None:
        progress_updates = []

        def capture_progress(
            stage: str,
            current: int,
            total: int | None,
        ) -> None:
            progress_updates.append(
                (stage, current, total),
            )

        build_index(
            self.root,
            progress_callback=capture_progress,
        )

        stages = {
            stage
            for stage, _, _ in progress_updates
        }

        self.assertIn("Discovering JSON files", stages)
        self.assertIn("Parsing and indexing", stages)
        self.assertIn("Indexing entity references", stages)
        self.assertIn("Indexing controllers", stages)
        self.assertIn("Resolving references", stages)

        # The final parsing update should report completion.
        parsing_updates = [
            (current, total)
            for stage, current, total in progress_updates
            if stage == "Parsing and indexing"
        ]

        self.assertTrue(parsing_updates)

        current, total = parsing_updates[-1]

        self.assertEqual(current, total)

    def test_accepts_valid_json_with_array_root(self) -> None:
        self.write_json(
            "texts/languages.json",
            ["en_US"],
        )

        index = build_index(self.root)

        self.assertEqual(index.discovered_files, 1)
        self.assertEqual(index.parse_failures, 0)
        self.assertEqual(len(index.documents), 1)

        document = index.documents[0]

        self.assertEqual(
            document.relative_path,
            "texts/languages.json",
        )

        self.assertEqual(
            document.data,
            ["en_US"],
        )

        self.assertEqual(index.count("entity"), 0)
        self.assertEqual(index.count("geometry"), 0)
        self.assertEqual(len(index.issues), 0)

    def test_indexes_legacy_geometry_definition(self) -> None:
        self.write_json(
            "models/entity/evocation_fang.json",
            {
                "format_version": "1.8.0",
                "geometry.evocation_fang": {
                    "visible_bounds_width": 1.5,
                    "visible_bounds_height": 3,
                    "bones": [],
                },
            },
        )

        index = build_index(self.root)

        definitions = index.find(
            "geometry",
            "geometry.evocation_fang",
        )

        self.assertEqual(len(definitions), 1)

        definition = definitions[0]

        self.assertEqual(
            definition.identifier,
            "geometry.evocation_fang",
        )

        self.assertEqual(
            definition.json_path,
            ("geometry.evocation_fang",),
        )

        self.assertEqual(
            definition.document.data["format_version"],
            "1.8.0",
        )

        self.assertEqual(
            definition.data["visible_bounds_width"],
            1.5,
        )

    def test_indexes_multiple_legacy_geometry_definitions(self) -> None:
        self.write_json(
            "models/entity/legacy.json",
            {
                "format_version": "1.8.0",
                "geometry.first": {
                    "bones": [],
                },
                "geometry.second": {
                    "bones": [],
                },
            },
        )

        index = build_index(self.root)

        self.assertEqual(index.count("geometry"), 2)

        self.assertEqual(
            len(index.find("geometry", "geometry.first")),
            1,
        )

        self.assertEqual(
            len(index.find("geometry", "geometry.second")),
            1,
        )

    def test_indexes_modern_and_legacy_geometry_in_same_document(self) -> None:
        self.write_json(
            "models/entity/mixed.json",
            {
                "format_version": "1.12.0",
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

        self.assertEqual(index.count("geometry"), 2)

        self.assertEqual(
            len(index.find("geometry", "geometry.modern")),
            1,
        )

        self.assertEqual(
            len(index.find("geometry", "geometry.legacy")),
            1,
        )

    def test_indexes_jsonc_animation_definitions(self) -> None:
        path = self.root / "animations" / "commented.json"

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        source = """
        {
            // Animation definitions can contain comments.
            "animations": {
                "animation.test.commented": {
                    "loop": true,

                    /*
                     * Comments between properties
                     * must not affect parsing.
                     */

                    "metadata": "https://example.com/*literal*/ // text",
                    "bones": {}
                }
            }
        }
        """

        path.write_text(
            source,
            encoding="utf-8",
        )

        index = build_index(self.root)

        self.assertEqual(index.discovered_files, 1)
        self.assertEqual(len(index.documents), 1)
        self.assertEqual(index.parse_failures, 0)
        self.assertEqual(len(index.issues), 0)

        definitions = index.find(
            "animation",
            "animation.test.commented",
        )

        self.assertEqual(len(definitions), 1)

        self.assertEqual(
            definitions[0].data["metadata"],
            "https://example.com/*literal*/ // text",
        )

    def test_unterminated_jsonc_comment_is_recorded_as_parse_failure(
        self,
    ) -> None:
        path = self.root / "animations" / "broken.json"

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        path.write_text(
            """
            {
                "animations": {
                    "animation.test.broken": {
                        /* unfinished comment
            """,
            encoding="utf-8",
        )

        index = build_index(self.root)

        self.assertEqual(index.discovered_files, 1)
        self.assertEqual(len(index.documents), 0)
        self.assertEqual(index.parse_failures, 1)
        self.assertEqual(len(index.issues), 1)

        self.assertEqual(
            index.issues[0].path,
            "animations/broken.json",
        )

        self.assertIn(
            "Unterminated block comment",
            index.issues[0].message,
        )

        self.assertEqual(
            index.count("animation"),
            0,
        )

    def test_indexes_molang_from_animation_properties_and_bones(
        self,
    ) -> None:
        self.write_json(
            "animations/molang_test.json",
            {
                "animations": {
                    "animation.test.molang": {
                        "anim_time_update": "query.anim_time",
                        "blend_weight": "query.is_baby ? 0.5 : 1.0",
                        "loop_delay": "query.variant * 0.1",
                        "start_delay": "query.is_baby ? 0.2 : 0.0",

                        "bones": {
                            "root": {
                                "rotation": [
                                    "query.life_time",
                                    0,
                                    0,
                                ],

                                "position": {
                                    "0.0": [
                                        0,
                                        "query.modified_move_speed",
                                        0,
                                    ],

                                    "1.0": {
                                        "pre": [
                                            "query.position_pre",
                                            0,
                                            0,
                                        ],

                                        "post": [
                                            "query.position_post",
                                            0,
                                            0,
                                        ],

                                        "lerp_mode": "catmullrom",
                                    },
                                },

                                "scale": (
                                    "query.is_baby ? 2.0 : 1.0"
                                ),

                                # This is not a Molang expression.
                                "relative_to": {
                                    "rotation": "entity",
                                },
                            },
                        },

                        "particle_effects": {
                            "0.5": {
                                "effect": "particles:test",
                                "locator": "root",
                                "pre_effect_script": (
                                    "variable.effect_time = query.life_time;"
                                ),
                            },
                        },
                    },
                },
            },
        )

        index = build_index(self.root)

        animation = index.find(
            "animation",
            "animation.test.molang",
        )[0]

        uses = [
            use
            for use in index.molang_uses
            if use.source is animation
        ]

        # Four animation-level expressions.
        # One rotation expression.
        # Three position expressions.
        # One scale expression.
        # One particle pre-effect script.
        self.assertEqual(len(uses), 10)

        expected_purposes = {
            "animation_anim_time_update",
            "animation_blend_weight",
            "animation_loop_delay",
            "animation_start_delay",
            "animation_bone_rotation",
            "animation_bone_position",
            "animation_bone_scale",
            "animation_particle_pre_effect_script",
        }

        self.assertEqual(
            {use.purpose for use in uses},
            expected_purposes,
        )

        uses_by_context = {
            use.context: use
            for use in uses
        }

        # Animation-level expression.
        self.assertEqual(
            uses_by_context["anim_time_update"].expression,
            "query.anim_time",
        )

        # Direct array channel expression.
        self.assertEqual(
            uses_by_context["bones.root.rotation[0]"].expression,
            "query.life_time",
        )

        # Time-keyed channel expression.
        self.assertEqual(
            uses_by_context["bones.root.position.0.0[1]"].expression,
            "query.modified_move_speed",
        )

        # Discontinuous keyframe expressions.
        self.assertEqual(
            uses_by_context[
                "bones.root.position.1.0.pre[0]"
            ].expression,
            "query.position_pre",
        )

        self.assertEqual(
            uses_by_context[
                "bones.root.position.1.0.post[0]"
            ].expression,
            "query.position_post",
        )

        # Direct scalar channel expression.
        self.assertEqual(
            uses_by_context["bones.root.scale"].expression,
            "query.is_baby ? 2.0 : 1.0",
        )

        # Particle effect script.
        self.assertEqual(
            uses_by_context[
                "particle_effects.0.5.pre_effect_script"
            ].expression,
            "variable.effect_time = query.life_time;",
        )

        # All expressions retain their original animation definition.
        self.assertTrue(
            all(use.source is animation for use in uses),
        )

        # Channel metadata and unrelated strings are not included.
        expressions = {
            use.expression
            for use in uses
        }

        self.assertNotIn("catmullrom", expressions)
        self.assertNotIn("entity", expressions)
        self.assertNotIn("particles:test", expressions)
        self.assertNotIn("root", expressions)


if __name__ == "__main__":
    unittest.main()
