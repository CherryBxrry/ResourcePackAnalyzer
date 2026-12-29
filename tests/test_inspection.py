import json
import tempfile
import unittest

from pathlib import Path

from resource_pack_analyzer.inspection import inspect_resource_pack


class TestResourcePackInspection(unittest.TestCase):

    def setUp(self) -> None:
        self.addon_temp_dir = tempfile.TemporaryDirectory()
        self.vanilla_temp_dir = tempfile.TemporaryDirectory()

        self.addon_root = Path(self.addon_temp_dir.name)
        self.vanilla_root = Path(self.vanilla_temp_dir.name)

        self.write_manifest(
            self.addon_root,
            "Test Add-on",
        )

        self.write_manifest(
            self.vanilla_root,
            "Test Vanilla Pack",
        )

    def tearDown(self) -> None:
        self.addon_temp_dir.cleanup()
        self.vanilla_temp_dir.cleanup()

    def write_manifest(
        self,
        root: Path,
        name: str,
    ) -> None:
        manifest = {
            "format_version": 2,
            "header": {
                "name": name,
                "description": "Test fixture",
                "uuid": "55555555-5555-4555-8555-555555555555",
                "version": [1, 0, 0],
                "min_engine_version": [1, 20, 0],
            },
            "modules": [
                {
                    "type": "resources",
                    "uuid": "66666666-6666-4666-8666-666666666666",
                    "version": [1, 0, 0],
                },
            ],
        }

        path = root / "manifest.json"

        path.write_text(
            json.dumps(manifest),
            encoding="utf-8",
        )

    def test_inspection_result_contains_both_resource_packs(self) -> None:
        result = inspect_resource_pack(
            self.addon_root,
            self.vanilla_root,
        )

        self.assertEqual(
            result.index.root,
            self.addon_root.resolve(),
        )

        self.assertEqual(
            result.vanilla.root,
            self.vanilla_root.resolve(),
        )

        self.assertEqual(
            result.vanilla.engine_version,
            (1, 20, 0),
        )

        self.assertEqual(
            result.vanilla.index.discovered_files,
            1,
        )


if __name__ == "__main__":
    unittest.main()
