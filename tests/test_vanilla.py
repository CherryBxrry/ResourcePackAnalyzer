"""Tests for vanilla resource-pack loading and isolation."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.indexer import build_index

from resource_pack_analyzer.vanilla import (
    VanillaResourcePackError,
    load_vanilla_resource_pack,
    parse_engine_version,
)

from tests.helpers.resource_packs import (
    write_animation_controller,
    write_entity,
    write_json,
    write_manifest,
)


class TestVanillaResourcePack(unittest.TestCase):

    def setUp(self) -> None:
        self.target_temp = tempfile.TemporaryDirectory()
        self.vanilla_temp = tempfile.TemporaryDirectory()

        self.target_root = Path(self.target_temp.name)
        self.vanilla_root = Path(self.vanilla_temp.name)

        write_manifest(
            self.target_root,
            engine_version=[1, 20, 0],
        )

        write_manifest(
            self.vanilla_root,
            engine_version=[1, 20, 0],
        )

    def tearDown(self) -> None:
        self.target_temp.cleanup()
        self.vanilla_temp.cleanup()

    def test_parses_array_engine_version(self) -> None:
        self.assertEqual(
            parse_engine_version(
                [1, 26, 70],
                field_name="test",
            ),
            (1, 26, 70),
        )

    def test_parses_string_engine_version(self) -> None:
        self.assertEqual(
            parse_engine_version(
                "1.26.70",
                field_name="test",
            ),
            (1, 26, 70),
        )

    def test_rejects_invalid_engine_version(self) -> None:
        invalid_values = (
            [1, 20],
            [1, 20, -1],
            [1, True, 0],
            "1.20",
            "invalid",
            None,
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(VanillaResourcePackError):
                    parse_engine_version(
                        value,
                        field_name="test",
                    )

    def test_accepts_compatible_vanilla_pack(self) -> None:
        result = load_vanilla_resource_pack(
            self.vanilla_root,
            required_engine_version=(1, 20, 0),
        )

        self.assertEqual(
            result.engine_version,
            (1, 20, 0),
        )

    def test_rejects_newer_vanilla_pack(self) -> None:
        write_manifest(
            self.vanilla_root,
            engine_version=[1, 26, 70],
        )

        with self.assertRaises(VanillaResourcePackError):
            load_vanilla_resource_pack(
                self.vanilla_root,
                required_engine_version=(1, 20, 0),
            )

    def test_vanilla_controller_data_remains_in_vanilla_index(self) -> None:
        write_animation_controller(
            self.vanilla_root,
            "controller.animation.vanilla",
            {
                "default": {
                    "transitions": [
                        {
                            "walking": "query.is_moving",
                        },
                    ],
                    "animations": [
                        {
                            "walk": "query.is_moving",
                        },
                    ],
                },
                "walking": {},
            },
        )

        vanilla_index = build_index(
            self.vanilla_root,
        )

        write_entity(
            self.target_root,
            "minecraft:example",
            animations={
                "controller": "controller.animation.vanilla",
                "walk": "animation.example.walk",
            },
        )

        write_json(
            self.target_root,
            "animations/walk.json",
            {
                "animations": {
                    "animation.example.walk": {},
                },
            },
        )

        target_index = build_index(
            self.target_root,
            fallback_index=vanilla_index,
        )

        # Vanilla controller transitions remain in vanilla.
        self.assertEqual(
            len(vanilla_index.transitions),
            1,
        )

        self.assertTrue(
            all(
                transition.controller.document.path.is_relative_to(
                    self.vanilla_root.resolve(),
                )
                    for transition in vanilla_index.transitions
            ),
        )

        # Vanilla transitions do not enter the target index.
        self.assertEqual(
            target_index.transitions,
            [],
        )

        # Vanilla controller Molang remains in the vanilla index.
        self.assertTrue(
            any(
                use.purpose == "animation_controller_transition"
                    for use in vanilla_index.molang_uses
            ),
        )

        self.assertFalse(
            any(
                use.source.identifier
                == "controller.animation.vanilla"
                    for use in target_index.molang_uses
            ),
        )

        # The target can still resolve an alias from the vanilla controller.
        self.assertTrue(
            any(
                resolution.status == "resolved"
                    for resolution in target_index.animation_alias_resolutions
            ),
        )

        resolution = next(
            resolution
                for resolution in target_index.animation_alias_resolutions
                if resolution.alias == "walk"
        )

        self.assertEqual(
            resolution.target_identifier,
            "animation.example.walk",
        )

        self.assertIs(
            resolution.controller,
            vanilla_index.find(
                "animation_controller",
                "controller.animation.vanilla",
            )[0],
        )

    def test_target_and_vanilla_indexes_remain_independent(self) -> None:
        write_json(
            self.target_root,
            "animations/target.json",
            {
                "animations": {
                    "animation.target": {},
                },
            },
        )

        write_json(
            self.vanilla_root,
            "animations/vanilla.json",
            {
                "animations": {
                    "animation.vanilla": {},
                },
            },
        )

        vanilla_index = build_index(self.vanilla_root)

        target_index = build_index(
            self.target_root,
            fallback_index=vanilla_index,
        )

        self.assertEqual(
            set(target_index.definitions.get("animation", {})),
            {"animation.target"},
        )

        self.assertEqual(
            set(vanilla_index.definitions.get("animation", {})),
            {"animation.vanilla"},
        )


if __name__ == "__main__":
    unittest.main()
