"""Tests for resource-reference resolution."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.indexer import build_index
from resource_pack_analyzer.resolution import (
    find_visible_definitions,
    visible_definitions,
)

from tests.helpers.resource_packs import (
    write_entity,
    write_geometry,
    write_json,
    write_manifest,
)


class TestResourceResolution(unittest.TestCase):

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

    def test_resolves_local_definition(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
        )

        write_geometry(
            self.target_root,
            "geometry.example",
        )

        index = build_index(self.target_root)

        owner = index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions, source = find_visible_definitions(
            index,
            None,
            "geometry",
            "geometry.example",
            owner,
        )

        self.assertEqual(len(definitions), 1)
        self.assertEqual(source, "resource_pack")

    def test_uses_vanilla_as_fallback(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
        )

        write_geometry(
            self.vanilla_root,
            "geometry.vanilla",
        )

        vanilla_index = build_index(self.vanilla_root)
        target_index = build_index(
            self.target_root,
            fallback_index=vanilla_index,
        )

        owner = target_index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions, source = find_visible_definitions(
            target_index,
            vanilla_index,
            "geometry",
            "geometry.vanilla",
            owner,
        )

        self.assertEqual(len(definitions), 1)
        self.assertEqual(source, "vanilla")

    def test_local_definition_takes_precedence_over_vanilla(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
        )

        write_geometry(
            self.target_root,
            "geometry.shared",
        )

        write_geometry(
            self.vanilla_root,
            "geometry.shared",
        )

        vanilla_index = build_index(self.vanilla_root)

        target_index = build_index(
            self.target_root,
            fallback_index=vanilla_index,
        )

        owner = target_index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions, source = find_visible_definitions(
            target_index,
            vanilla_index,
            "geometry",
            "geometry.shared",
            owner,
        )

        self.assertEqual(len(definitions), 1)
        self.assertEqual(source, "resource_pack")

    def test_subpack_definition_overrides_base_definition(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
            relative_path="subpacks/SP1/entity/example.json",
        )

        write_json(
            self.target_root,
            "models/base.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.example",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        write_json(
            self.target_root,
            "subpacks/SP1/models/override.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.example",
                        },
                        "bones": [
                            {
                                "name": "override_bone",
                            },
                        ],
                    },
                ],
            },
        )

        index = build_index(self.target_root)

        owner = index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions = visible_definitions(
            index,
            "geometry",
            "geometry.example",
            owner,
        )

        self.assertEqual(len(definitions), 1)

        self.assertEqual(
            definitions[0].document.subpack,
            "SP1",
        )

    def test_base_owner_does_not_see_subpack_definition(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
            relative_path="entity/example.json",
        )

        write_json(
            self.target_root,
            "subpacks/SP1/models/example.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.example",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        index = build_index(self.target_root)

        owner = index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions = visible_definitions(
            index,
            "geometry",
            "geometry.example",
            owner,
        )

        self.assertEqual(definitions, [])

    def test_duplicate_local_definitions_are_not_replaced_by_vanilla(self) -> None:
        write_entity(
            self.target_root,
            "minecraft:example",
        )

        write_geometry(
            self.target_root,
            "geometry.duplicate",
            relative_path="models/first.json",
        )

        write_geometry(
            self.target_root,
            "geometry.duplicate",
            relative_path="models/second.json",
        )

        write_geometry(
            self.vanilla_root,
            "geometry.duplicate",
        )

        vanilla_index = build_index(self.vanilla_root)

        target_index = build_index(
            self.target_root,
            fallback_index=vanilla_index,
        )

        owner = target_index.find(
            "entity",
            "minecraft:example",
        )[0]

        definitions, source = find_visible_definitions(
            target_index,
            vanilla_index,
            "geometry",
            "geometry.duplicate",
            owner,
        )

        self.assertEqual(len(definitions), 2)
        self.assertEqual(source, "resource_pack")


if __name__ == "__main__":
    unittest.main()
