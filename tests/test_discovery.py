"""Tests for resource-pack file discovery."""

import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.discovery import (
    discover_json_files,
    get_relative_path,
    get_subpack,
)

from tests.helpers.resource_packs import write_text


class TestResourceDiscovery(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_discovers_json_files_recursively(self) -> None:
        write_text(self.root, "manifest.json", "{}")
        write_text(self.root, "entity/example.json", "{}")
        write_text(self.root, "models/example.json", "{}")

        paths = list(
            discover_json_files(self.root),
        )

        relative_paths = {
            get_relative_path(self.root, path)
            for path in paths
        }

        self.assertEqual(
            relative_paths,
            {
                "manifest.json",
                "entity/example.json",
                "models/example.json",
            },
        )

    def test_discovers_subpack_files(self) -> None:
        write_text(
            self.root,
            "subpacks/SP1/models/example.json",
            "{}",
        )

        paths = list(
            discover_json_files(self.root),
        )

        self.assertEqual(len(paths), 1)

        self.assertEqual(
            get_relative_path(self.root, paths[0]),
            "subpacks/SP1/models/example.json",
        )

    def test_ignores_non_json_files(self) -> None:
        write_text(self.root, "README.md", "test")
        write_text(self.root, "texture.png", "test")
        write_text(self.root, "entity/example.json", "{}")

        paths = list(
            discover_json_files(self.root),
        )

        self.assertEqual(len(paths), 1)

    def test_ignores_development_directories(self) -> None:
        write_text(self.root, ".git/config.json", "{}")
        write_text(self.root, ".venv/config.json", "{}")
        write_text(self.root, "entity/example.json", "{}")

        paths = list(
            discover_json_files(self.root),
        )

        self.assertEqual(len(paths), 1)

        self.assertEqual(
            get_relative_path(self.root, paths[0]),
            "entity/example.json",
        )

    def test_discovery_is_case_insensitive_for_json_extension(self) -> None:
        write_text(self.root, "one.JSON", "{}")
        write_text(self.root, "two.JsOn", "{}")
        write_text(self.root, "three.txt", "{}")

        paths = list(
            discover_json_files(self.root),
        )

        self.assertEqual(len(paths), 2)

    def test_discovery_order_is_deterministic(self) -> None:
        write_text(self.root, "z.json", "{}")
        write_text(self.root, "a.json", "{}")
        write_text(self.root, "m.json", "{}")

        paths = list(
            discover_json_files(self.root),
        )

        relative_paths = [
            get_relative_path(self.root, path)
            for path in paths
        ]

        self.assertEqual(
            relative_paths,
            [
                "a.json",
                "m.json",
                "z.json",
            ],
        )

    def test_relative_path_uses_forward_slashes(self) -> None:
        path = self.root / "entity" / "example.json"

        result = get_relative_path(
            self.root,
            path,
        )

        self.assertEqual(
            result,
            "entity/example.json",
        )

    def test_identifies_subpack(self) -> None:
        self.assertEqual(
            get_subpack("subpacks/SP1/models/example.json"),
            "SP1",
        )

    def test_subpack_detection_is_case_insensitive(self) -> None:
        self.assertEqual(
            get_subpack("SUBPACKS/SP2/models/example.json"),
            "SP2",
        )

    def test_returns_none_for_base_pack(self) -> None:
        self.assertIsNone(
            get_subpack("models/example.json"),
        )

    def test_invalid_directory_raises_error(self) -> None:
        path = self.root / "missing"

        with self.assertRaises(NotADirectoryError):
            list(discover_json_files(path))


if __name__ == "__main__":
    unittest.main()
