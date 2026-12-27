import json
import tempfile
import unittest

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from resource_pack_analyzer.cli import main, print_inspection
from resource_pack_analyzer.indexer import build_index


class TestResourcePackCli(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.create_resource_pack()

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

    def create_resource_pack(self) -> None:
        self.write_json(
            "entity/example.json",
            {
                "minecraft:client_entity": {
                    "description": {
                        "identifier": "minecraft:example",
                        "geometry": {
                            "baby": "geometry.baby",
                            "default": "geometry.default",
                        },
                        "render_controllers": [
                            {
                                "controller.render.example": "q.is_sheared",
                            },
                        ],
                    },
                },
            },
        )

        self.write_json(
            "models/example.json",
            {
                "minecraft:geometry": [
                    {
                        "description": {
                            "identifier": "geometry.baby",
                        },
                        "bones": [],
                    },
                    {
                        "description": {
                            "identifier": "geometry.default",
                        },
                        "bones": [],
                    },
                ],
            },
        )

        self.write_json(
            "render_controllers/example.json",
            {
                "render_controllers": {
                    "controller.render.example": {
                        "geometry": (
                            "q.is_baby ? "
                            "Geometry.baby : Geometry.default"
                        ),
                    },
                },
            },
        )

    def test_print_inspection_includes_geometry_summary(self) -> None:
        index = build_index(self.root)

        output = StringIO()

        with redirect_stdout(output):
            print_inspection(index)

        report = output.getvalue()

        self.assertIn(
            "RENDER-CONTROLLER GEOMETRY",
            report,
        )

        self.assertIn(
            "Controllers with geometry: 1",
            report,
        )

        self.assertIn(
            "Possible geometry selections: 2",
            report,
        )

        self.assertIn(
            "resolved",
            report,
        )

        # Detailed resolution information should be opt-in.
        self.assertNotIn(
            "Activation condition:",
            report,
        )

    def test_geometry_details_flag_prints_resolution_information(
        self,
    ) -> None:
        output = StringIO()

        with (
            patch(
                "sys.argv",
                [
                    "resource_pack_analyzer",
                    "inspect",
                    str(self.root),
                    "--geometry-details",
                ],
            ),
            redirect_stdout(output),
        ):
            main()

        report = output.getvalue()

        self.assertIn(
            "GEOMETRY RESOLUTION DETAILS",
            report,
        )

        self.assertIn(
            "Owner:      minecraft:example",
            report,
        )

        self.assertIn(
            "Controller: controller.render.example",
            report,
        )

        self.assertIn(
            "Activation condition: q.is_sheared",
            report,
        )

        self.assertIn(
            "when q.is_baby",
            report,
        )

        self.assertIn(
            "unless q.is_baby",
            report,
        )

        self.assertIn(
            "geometry.baby",
            report,
        )

        self.assertIn(
            "geometry.default",
            report,
        )


if __name__ == "__main__":
    unittest.main()
