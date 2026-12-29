"""Tests for Molang validation."""

import unittest

from pathlib import Path
from unittest.mock import patch

from resource_pack_analyzer.analysis.molang_validation import (
    analyze_molang,
)

from resource_pack_analyzer.models import (
    JsonDocument,
    MolangUse,
    ResourceDefinition,
    ResourcePackIndex,
)

from resource_pack_analyzer.parsers import (
    parse_molang,
)


class TestMolangValidation(unittest.TestCase):

    def setUp(self) -> None:
        self.index = ResourcePackIndex(
            root=Path("."),
        )

        document = JsonDocument(
            path=Path("entity/test.json"),
            relative_path="entity/test.json",
            data={},
        )

        self.source = ResourceDefinition(
            kind="entity",
            identifier="minecraft:test",
            document=document,
            json_path=(
                "minecraft:client_entity",
                "description",
            ),
            data={},
        )

    def add_use(
        self,
        expression: str,
        *,
        purpose: str = "entity_animate_condition",
        context: str | None = None,
        path_position: int = 0,
    ) -> None:
        self.index.molang_uses.append(
            MolangUse(
                source=self.source,
                purpose=purpose,
                expression=expression,
                context=context,
                json_paths=(
                    self.source.json_path
                    + (
                        "scripts",
                        path_position,
                    ),
                ),
            ),
        )

    def test_handles_empty_index(self) -> None:
        result = analyze_molang(self.index)

        self.assertEqual(result.total_occurrences, 0)
        self.assertEqual(result.unique_expressions, 0)
        self.assertEqual(result.parsed_unique_expressions, 0)
        self.assertEqual(result.failed_occurrences, 0)
        self.assertEqual(result.failures, ())

    def test_parses_each_unique_expression_once(self) -> None:
        self.add_use(
            "query.life_time",
            context="first",
        )

        self.add_use(
            "query.life_time",
            context="second",
        )

        self.add_use(
            "query.anim_time",
            context="third",
        )

        original_parser = parse_molang

        with patch(
                "resource_pack_analyzer.analysis.molang_validation.parse_molang",
                wraps=original_parser,
        ) as parser:
            result = analyze_molang(self.index)

        self.assertEqual(parser.call_count, 2)

        self.assertEqual(result.total_occurrences, 3)
        self.assertEqual(result.unique_expressions, 2)
        self.assertEqual(result.parsed_unique_expressions, 2)

    def test_groups_parser_failures(self) -> None:
        self.add_use(
            "query.speed +",
            context="first",
        )

        self.add_use(
            "query.speed +",
            context="second",
        )

        self.add_use(
            "query.life_time",
        )

        result = analyze_molang(self.index)

        self.assertEqual(result.total_occurrences, 3)
        self.assertEqual(result.unique_expressions, 2)

        self.assertEqual(
            result.parser_rejected_unique_expressions,
            1,
        )

        self.assertEqual(result.failed_occurrences, 2)

        failure = result.failures[0]

        self.assertEqual(
            failure.expression,
            "query.speed +",
        )

        self.assertEqual(
            failure.status,
            "parser_rejected",
        )

        self.assertEqual(
            failure.occurrence_count,
            2,
        )

    def test_retains_all_failure_source_locations(self) -> None:
        self.add_use(
            "query.speed +",
            path_position=0,
        )

        self.add_use(
            "query.speed +",
            path_position=1,
        )

        result = analyze_molang(self.index)

        failure = result.failures[0]

        paths = {
            use.json_paths[0]
            for use in failure.occurrences
        }

        self.assertEqual(
            paths,
            {
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    0,
                ),
                (
                    "minecraft:client_entity",
                    "description",
                    "scripts",
                    1,
                ),
            },
        )

    def test_classifies_recursion_limit(self) -> None:
        self.add_use("deep_expression")

        original_parser = parse_molang

        def fake_parser(expression: str):
            if expression == "deep_expression":
                raise RecursionError

            return original_parser(expression)

        with patch(
                "resource_pack_analyzer.analysis.molang_validation.parse_molang",
                side_effect=fake_parser,
        ):
            result = analyze_molang(self.index)

        self.assertEqual(
            result.parser_limit_unique_expressions,
            1,
        )

        self.assertEqual(
            result.failures[0].status,
            "parser_limit",
        )

    def test_script_completeness_is_preserved(self) -> None:
        self.index.molang_uses.append(
            MolangUse(
                source=self.source,
                purpose="entity_pre_animation",
                expression="query.life_time",
                script_complete=False,
            ),
        )

        result = analyze_molang(self.index)

        # Completeness is retained on the original source data.
        self.assertFalse(
            self.index.molang_uses[0].script_complete,
        )

        # A syntactically parseable expression remains parseable.
        self.assertEqual(
            result.parsed_unique_expressions,
            1,
        )


if __name__ == "__main__":
    unittest.main()
