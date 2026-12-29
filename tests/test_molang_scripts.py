import unittest
from pathlib import Path

from resource_pack_analyzer.analysis.molang_scripts import (
    coalesce_molang_uses,
    iter_molang_script_expressions,
)
from resource_pack_analyzer.models import (
    JsonDocument,
    MolangUse,
    ResourceDefinition,
)
from resource_pack_analyzer.parsers import parse_molang


def make_source(identifier="minecraft:test"):
    """Create a minimal resource definition for Molang tests."""

    document = JsonDocument(
        path=Path("entity/test.entity.json"),
        relative_path="entity/test.entity.json",
        data={},
    )

    return ResourceDefinition(
        kind="entity",
        identifier=identifier,
        document=document,
        json_path=(
            "minecraft:client_entity",
            "description",
        ),
        data={},
    )


def make_uses(expressions, source=None):
    """Create MolangUse objects with sequential script contexts."""

    if source is None:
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


class TestIterMolangScriptExpressions(unittest.TestCase):

    def test_keeps_ordinary_expressions_separate(self):
        expressions = [
            "v.first = 1.0;",
            "v.second = 2.0;",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 2)

        self.assertEqual(
            [item.expression for item in result],
            expressions,
        )

        self.assertTrue(
            all(item.is_complete for item in result),
        )

    def test_combines_conditional_block_across_entries(self):
        expressions = [
            "v.before = 1.0;",
            "(v.condition) ? {",
            "  t.first = 2.0;",
            "  t.second = 3.0;",
            "};",
            "v.after = 4.0;",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 3)

        self.assertEqual(
            result[0].expression,
            "v.before = 1.0;",
        )

        self.assertEqual(
            result[1].expression,
            (
                "(v.condition) ? {\n"
                "  t.first = 2.0;\n"
                "  t.second = 3.0;\n"
                "};"
            ),
        )

        self.assertEqual(
            result[2].expression,
            "v.after = 4.0;",
        )

        self.assertEqual(
            (result[1].start_index, result[1].end_index),
            (1, 4),
        )

        self.assertTrue(result[1].is_complete)

    def test_handles_nested_blocks(self):
        expressions = [
            "(v.outer) ? {",
            "  t.inner = (v.inner) ? {",
            "    t.value = 1.0;",
            "  };",
            "};",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].is_complete)

        self.assertEqual(
            result[0].expression,
            "\n".join(expressions),
        )

    def test_ignores_braces_inside_string_literals(self):
        expressions = [
            "v.message = 'this } is not a block {';",
            "(v.condition) ? {",
            "  t.value = 1.0;",
            "};",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 2)

        self.assertEqual(
            result[0].expression,
            expressions[0],
        )

        self.assertTrue(result[1].is_complete)

    def test_ignores_braces_inside_comments(self):
        expressions = [
            "(v.condition) ? { // This } does not close the block",
            "  t.value = 1.0;",
            "};",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].is_complete)

    def test_reports_unclosed_block_as_incomplete(self):
        expressions = [
            "(v.condition) ? {",
            "  t.value = 1.0;",
        ]

        result = list(
            iter_molang_script_expressions(expressions),
        )

        self.assertEqual(len(result), 1)
        self.assertFalse(result[0].is_complete)

        self.assertEqual(
            result[0].expression,
            "\n".join(expressions),
        )

    def test_reports_unmatched_closing_brace_as_incomplete(self):
        result = list(
            iter_molang_script_expressions(["};"]),
        )

        self.assertEqual(len(result), 1)
        self.assertFalse(result[0].is_complete)


class TestCoalesceMolangUses(unittest.TestCase):

    def test_combines_only_entries_from_same_script(self):
        expressions = [
            "v.before = 1.0;",
            "(v.condition) ? {",
            "  t.value = 2.0;",
            "};",
            "v.after = 3.0;",
        ]

        uses = make_uses(expressions)

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 3)

        self.assertEqual(
            result[1].context,
            "1-3",
        )

        self.assertEqual(
            result[1].expression,
            (
                "(v.condition) ? {\n"
                "  t.value = 2.0;\n"
                "};"
            ),
        )

        self.assertEqual(
            result[1].json_paths,
            (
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
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    "pre_animation",
                    3,
                ),
            ),
        )

        # The original list and expressions remain untouched.
        self.assertEqual(len(uses), 5)
        self.assertEqual(uses[1].expression, "(v.condition) ? {")

    def test_does_not_combine_different_sources(self):
        first_source = make_source("minecraft:first")
        second_source = make_source("minecraft:second")

        uses = [
            MolangUse(
                source=first_source,
                purpose="entity_pre_animation",
                expression="(v.first) ? {",
                context="0",
            ),
            MolangUse(
                source=second_source,
                purpose="entity_pre_animation",
                expression="(v.second) ? {",
                context="0",
            ),
        ]

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 2)

        self.assertEqual(
            [use.expression for use in result],
            [use.expression for use in uses],
        )

    def test_does_not_combine_non_script_molang_uses(self):
        source = make_source()

        uses = [
            MolangUse(
                source=source,
                purpose="animation_controller_transition",
                expression="(v.condition) ? {",
                context="first",
            ),
            MolangUse(
                source=source,
                purpose="animation_controller_transition",
                expression="};",
                context="second",
            ),
        ]

        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 2)

        self.assertEqual(
            [use.expression for use in result],
            [use.expression for use in uses],
        )

    def test_combined_conditional_block_is_parseable(self):
        expressions = [
            "(v.melee_spear_equipped) ? {",
            "  t.melee_spear_use_finish_raise_tick = query.kinetic_weapon_delay;",
            (
                "  t.melee_spear_use_finish_sway_tick = "
                "t.melee_spear_use_finish_raise_tick + "
                "query.kinetic_weapon_dismount_duration;"
            ),
            "};",
        ]

        uses = make_uses(expressions)
        result = coalesce_molang_uses(uses)

        self.assertEqual(len(result), 1)

        # This should not raise MolangSyntaxError.
        parsed = parse_molang(result[0].expression)

        self.assertEqual(len(parsed.statements), 1)


if __name__ == "__main__":
    unittest.main()
