
import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.indexer import build_index


class TestResourcePackIndexer(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_json(self, relative_path: str, data: dict) -> None:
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
                        },
                        "render_controllers": [
                            "controller.render.test",
                        ],
                    }
                }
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
                ]
            },
        )

        self.write_json(
            "animations/test.json",
            {
                "animations": {
                    "animation.test.walk": {
                        "loop": True,
                        "bones": {},
                    }
                }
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
                                    }
                                ]
                            },
                            "moving": {
                                "animations": [
                                    "walk",
                                ]
                            },
                        },
                    }
                }
            },
        )

        self.write_json(
            "render_controllers/test.json",
            {
                "render_controllers": {
                    "controller.render.test": {
                        "geometry": "Geometry.default",
                    }
                }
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

        statuses = {
            reference.relationship: reference.status
            for reference in index.references
        }

        self.assertEqual(
            statuses["geometry_binding"],
            "resolved",
        )

        self.assertEqual(
            statuses["animation_binding"],
            "resolved",
        )

        self.assertEqual(
            statuses["render_controller_binding"],
            "resolved",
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

    def test_animation_alias_remains_contextual(self) -> None:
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
                    }
                ]
            },
        )

        index = build_index(self.root)

        subpacks = {
            document.subpack
            for document in index.documents
        }

        self.assertIn("SP1", subpacks)


if __name__ == "__main__":
    unittest.main()
