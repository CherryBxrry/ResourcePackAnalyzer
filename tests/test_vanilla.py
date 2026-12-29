import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.analysis import (
    analyze_render_controller_geometry,
)
from resource_pack_analyzer.indexer import build_index
from resource_pack_analyzer.vanilla import (
    VanillaResourcePackError,
    load_vanilla_resource_pack,
    read_manifest_engine_version,
)


class TestVanillaResourcePack(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.vanilla_root = self.root / "vanilla"
        self.addon_root = self.root / "addon"

        self.vanilla_root.mkdir()
        self.addon_root.mkdir()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_json(
        self,
        root: Path,
        relative_path: str,
        data: dict,
    ) -> None:
        path = root / relative_path

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with path.open("w", encoding="utf-8") as file:
            json.dump(data, file)

    def add_manifest(
        self,
        root: Path,
        version: list[int] | str,
    ) -> None:
        self.write_json(
            root,
            "manifest.json",
            {
                "format_version": 2,
                "header": {
                    "name": "Test Resource Pack",
                    "description": "Test",
                    "uuid": "00000000-0000-0000-0000-000000000001",
                    "version": [1, 0, 0],
                    "min_engine_version": version,
                },
                "modules": [
                    {
                        "type": "resources",
                        "uuid": "00000000-0000-0000-0000-000000000002",
                        "version": [1, 0, 0],
                    },
                ],
            },
        )

    def add_geometry(
        self,
        root: Path,
        identifier: str,
        relative_path: str = "models/test.json",
    ) -> None:
        self.write_json(
            root,
            relative_path,
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": identifier,
                        },
                        "bones": [],
                    },
                ],
            },
        )

    def add_entity(
        self,
        root: Path,
        geometry_identifier: str,
        controller_identifier: str,
    ) -> None:
        self.write_json(
            root,
            "entity/test.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:test",
                        "geometry": {
                            "default": geometry_identifier,
                        },
                        "render_controllers": [
                            controller_identifier,
                        ],
                    },
                },
            },
        )

    def add_render_controller(
        self,
        root: Path,
        identifier: str,
        relative_path: str = "render_controllers/test.json",
    ) -> None:
        self.write_json(
            root,
            relative_path,
            {
                "render_controllers": {
                    identifier: {
                        "geometry": "Geometry.default",
                    },
                },
            },
        )

    def test_reads_engine_version_from_manifest(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            [1, 26, 70],
        )

        self.assertEqual(
            read_manifest_engine_version(self.vanilla_root),
            (1, 26, 70),
        )

    def test_rejects_missing_manifest(self) -> None:
        with self.assertRaises(VanillaResourcePackError):
            read_manifest_engine_version(self.vanilla_root)

    def test_rejects_invalid_engine_version(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            [1, 26],
        )

        with self.assertRaises(VanillaResourcePackError):
            read_manifest_engine_version(self.vanilla_root)

    def test_rejects_boolean_engine_version_component(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            [1, True, 70],
        )

        with self.assertRaises(VanillaResourcePackError):
            read_manifest_engine_version(self.vanilla_root)

    def test_rejects_vanilla_pack_requiring_newer_engine(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            [1, 26, 70],
        )

        with self.assertRaises(VanillaResourcePackError):
            load_vanilla_resource_pack(
                self.vanilla_root,
                required_engine_version=(1, 20, 0),
            )

    def test_accepts_compatible_vanilla_pack(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            [1, 20, 0],
        )

        vanilla = load_vanilla_resource_pack(
            self.vanilla_root,
            required_engine_version=(1, 26, 70),
        )

        self.assertEqual(
            vanilla.engine_version,
            (1, 20, 0),
        )

        self.assertIsNotNone(vanilla.index)

    def test_rejects_missing_vanilla_directory(self) -> None:
        missing_root = self.root / "missing"

        with self.assertRaises(VanillaResourcePackError):
            load_vanilla_resource_pack(
                missing_root,
                required_engine_version=(1, 26, 70),
            )

    def test_resolves_geometry_from_vanilla(self) -> None:
        self.add_manifest(self.vanilla_root, [1, 20, 0])
        self.add_manifest(self.addon_root, [1, 26, 70])

        self.add_geometry(
            self.vanilla_root,
            "geometry.vanilla_test",
        )

        self.add_entity(
            self.addon_root,
            "geometry.vanilla_test",
            "controller.render.test",
        )

        self.add_render_controller(
            self.addon_root,
            "controller.render.test",
        )

        vanilla_index = build_index(self.vanilla_root)

        addon_index = build_index(
            self.addon_root,
            fallback_index=vanilla_index,
        )

        geometry_reference = next(
            reference
                for reference in addon_index.references
                if reference.relationship == "geometry_binding"
        )

        self.assertEqual(geometry_reference.status, "resolved")
        self.assertEqual(
            geometry_reference.resolution_source,
            "vanilla",
        )

        analysis = analyze_render_controller_geometry(
            addon_index,
            fallback_index=vanilla_index,
        )

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(
            resolution.target_source,
            "vanilla",
        )
        self.assertEqual(
            resolution.target_identifier,
            "geometry.vanilla_test",
        )

    def test_addon_geometry_overrides_vanilla_geometry(self) -> None:
        self.add_manifest(self.vanilla_root, [1, 20, 0])
        self.add_manifest(self.addon_root, [1, 26, 70])

        self.add_geometry(
            self.vanilla_root,
            "geometry.shared",
        )

        self.add_geometry(
            self.addon_root,
            "geometry.shared",
        )

        self.add_entity(
            self.addon_root,
            "geometry.shared",
            "controller.render.test",
        )

        self.add_render_controller(
            self.addon_root,
            "controller.render.test",
        )

        vanilla_index = build_index(self.vanilla_root)

        addon_index = build_index(
            self.addon_root,
            fallback_index=vanilla_index,
        )

        analysis = analyze_render_controller_geometry(
            addon_index,
            fallback_index=vanilla_index,
        )

        resolution = analysis.resolutions[0]

        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(
            resolution.target_source,
            "resource_pack",
        )

    def test_uses_vanilla_render_controller(self) -> None:
        self.add_manifest(self.vanilla_root, [1, 20, 0])
        self.add_manifest(self.addon_root, [1, 26, 70])

        self.add_geometry(
            self.vanilla_root,
            "geometry.vanilla_test",
        )

        self.add_render_controller(
            self.vanilla_root,
            "controller.render.vanilla_test",
        )

        self.add_entity(
            self.addon_root,
            "geometry.vanilla_test",
            "controller.render.vanilla_test",
        )

        vanilla_index = build_index(self.vanilla_root)

        addon_index = build_index(
            self.addon_root,
            fallback_index=vanilla_index,
        )

        controller_reference = next(
            reference
                for reference in addon_index.references
                if reference.relationship == "render_controller_binding"
        )

        self.assertEqual(controller_reference.status, "resolved")
        self.assertEqual(
            controller_reference.resolution_source,
            "vanilla",
        )

        analysis = analyze_render_controller_geometry(
            addon_index,
            fallback_index=vanilla_index,
        )

        self.assertEqual(len(analysis.resolutions), 1)

        resolution = analysis.resolutions[0]

        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(
            resolution.target_source,
            "vanilla",
        )
        self.assertEqual(
            resolution.controller.identifier,
            "controller.render.vanilla_test",
        )

    def test_missing_geometry_in_both_packs_remains_missing(self) -> None:
        self.add_manifest(self.vanilla_root, [1, 20, 0])
        self.add_manifest(self.addon_root, [1, 26, 70])

        self.add_entity(
            self.addon_root,
            "geometry.does_not_exist",
            "controller.render.test",
        )

        self.add_render_controller(
            self.addon_root,
            "controller.render.test",
        )

        vanilla_index = build_index(self.vanilla_root)

        addon_index = build_index(
            self.addon_root,
            fallback_index=vanilla_index,
        )

        analysis = analyze_render_controller_geometry(
            addon_index,
            fallback_index=vanilla_index,
        )

        self.assertEqual(len(analysis.resolutions), 1)
        self.assertEqual(
            analysis.resolutions[0].status,
            "missing_target",
        )
        self.assertIsNone(
            analysis.resolutions[0].target_source,
        )

    def test_reads_engine_version_from_manifest_string(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            "1.26.40",
        )

        self.assertEqual(
            read_manifest_engine_version(self.vanilla_root),
            (1, 26, 40),
        )

    def test_rejects_malformed_engine_version_string(self) -> None:
        self.add_manifest(
            self.vanilla_root,
            "1.26",
        )

        with self.assertRaises(VanillaResourcePackError):
            read_manifest_engine_version(self.vanilla_root)


if __name__ == "__main__":
    unittest.main()
