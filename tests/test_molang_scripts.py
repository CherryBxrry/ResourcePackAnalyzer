"""Tests for reconstruction of multi-entry Molang scripts."""

import unittest
from pathlib import Path

from resource_pack_analyzer.analysis.molang_scripts import (
    coalesce_molang_uses,
    iter_script_expressions,
)
from resource_pack_analyzer.models import (
    JsonDocument,
    MolangUse,
    ResourceDefinition,
)


def make_source() -> ResourceDefinition:
    """Create a minimal entity definition for testing."""

    document = JsonDocument(
        path=Path("entity/example.json"),
        relative_path="entity/example.json",
        data={},
    )

    return ResourceDefinition(
        kind="entity",
        identifier="minecraft:example",
        document=document,
        json_path=(
            "minecraft:client_entity",
            "description",
        ),
        data={},
    )


def make_uses(
    expressions: list[str],
) -> list[MolangUse]:
    """Create uses with original JSON source paths."""

    source = make_source()

    return [
        MolangUse(
            source=source,
            purpose="entity_pre_animation",
            expression=expression,
            context=str(position),
            json_paths=(
                source.json_path
                + (
                    "scripts",
                    "pre_animation",
                    position,
                ),
            ),
        )
        for position, expression in enumerate(expressions)
    ]


class TestIterScriptExpressions(unittest.TestCase):
    def test_keeps_ordinary_expressions_separate(self) -> None:
        expressions = [
            "v.first = 1.0;",
            "v.second = 2.0;",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 2)

        self.assertEqual(
            [item.expression for item in result],
            expressions,
        )

        self.assertTrue(
            all(item.is_complete for item in result),
        )

    def test_combines_conditional_blocks(self) -> None:
        expressions = [
            "(v.condition) ? {",
            "    t.first = 1.0;",
            "};",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)

        self.assertTrue(result[0].is_complete)

        self.assertEqual(
            (result[0].start_index, result[0].end_index),
            (0, 2),
        )

    def test_handles_nested_blocks(self) -> None:
        expressions = [
            "(v.outer) ? {",
            "    t.inner = (v.inner) ? {",
            "        t.value = 1.0;",
            "    };",
            "};",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)

        self.assertTrue(result[0].is_complete)

    def test_ignores_braces_inside_string_literals(self) -> None:
        expressions = [
            "v.text = 'this } is not a block {';",
            "(v.condition) ? {",
            "    t.value = 1.0;",
            "};",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 2)
        self.assertTrue(result[1].is_complete)

    def test_ignores_braces_inside_comments(self) -> None:
        expressions = [
            "(v.condition) ? { // } is inside a comment",
            "    t.value = 1.0;",
            "};",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].is_complete)

    def test_preserves_unclosed_blocks(self) -> None:
        expressions = [
            "(v.condition) ? {",
            "    t.value = 1.0;",
        ]

        result = list(
            iter_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)
        self.assertFalse(result[0].is_complete)

        self.assertEqual(
            result[0].expression,
            "\n".join(expressions),
        )


class TestCoalesceMolangUses(unittest.TestCase):
    def test_combines_script_entries(self) -> None:
        uses = make_uses(
            [
                "v.before = 1.0;",
                "(v.condition) ? {",
                "    t.value = 2.0;",
                "};",
                "v.after = 3.0;",
            ]
        )

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 3)

        self.assertEqual(
            result[1].expression,
            ("(v.condition) ? {\n    t.value = 2.0;\n};"),
        )

    def test_preserves_all_original_json_paths(self) -> None:
        uses = make_uses(
            [
                "(v.condition) ? {",
                "    t.value = 2.0;",
                "};",
            ]
        )

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 1)

        self.assertEqual(
            result[0].json_paths,
            (
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    0,
                ),
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    1,
                ),
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    2,
                ),
            ),
        )

    def test_marks_reconstructed_unclosed_block_incomplete(self) -> None:
        uses = make_uses(
            [
                "(v.condition) ? {",
                "t.value = 1.0;",
            ]
        )

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 1)
        self.assertFalse(result[0].script_complete)

    def test_does_not_mutate_original_collection(self) -> None:
        uses = make_uses(
            [
                "(v.condition) ? {",
                "t.value = 1.0;",
                "};",
            ]
        )

        original_expressions = [use.expression for use in uses]

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(uses), 3)

        self.assertEqual(
            [use.expression for use in uses],
            original_expressions,
        )

        self.assertEqual(len(result), 1)

    def test_does_not_coalesce_other_purposes(self) -> None:
        source = make_source()

        uses = [
            MolangUse(
                source=source,
                purpose="animation_controller_transition",
                expression="(v.condition) ? {",
                json_paths=(),
            ),
            MolangUse(
                source=source,
                purpose="animation_controller_transition",
                expression="};",
                json_paths=(),
            ),
        ]

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
