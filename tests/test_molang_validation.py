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
from resource_pack_analyzer.parsers.molang import parse_molang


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
            json_path=(),
            data={},
        )

    def add_use(
        self,
        expression: str,
        purpose: str = "entity_initialize",
        context: str | None = None,
    ) -> None:
        self.index.molang_uses.append(
            MolangUse(
                source=self.source,
                purpose=purpose,
                expression=expression,
                context=context,
            ),
        )

    def test_handles_empty_index(self) -> None:
        result = analyze_molang(self.index)

        self.assertEqual(result.total_occurrences, 0)
        self.assertEqual(result.unique_expressions, 0)
        self.assertEqual(result.parsed_unique_expressions, 0)
        self.assertEqual(result.parser_rejected_unique_expressions, 0)
        self.assertEqual(result.parser_limit_unique_expressions, 0)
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
        self.assertEqual(result.parser_rejected_unique_expressions, 0)
        self.assertEqual(result.failed_occurrences, 0)

    def test_groups_failed_expressions_and_occurrences(self) -> None:
        self.add_use(
            "query.speed +",
            purpose="entity_initialize",
        )

        self.add_use(
            "query.speed +",
            purpose="animation_bone_rotation",
        )

        self.add_use(
            "query.life_time",
        )

        result = analyze_molang(self.index)

        self.assertEqual(result.total_occurrences, 3)
        self.assertEqual(result.unique_expressions, 2)
        self.assertEqual(result.parsed_unique_expressions, 1)

        self.assertEqual(
            result.parser_rejected_unique_expressions,
            1,
        )

        self.assertEqual(result.failed_occurrences, 2)

        self.assertEqual(len(result.failures), 1)

        failure = result.failures[0]

        self.assertEqual(
            failure.expression,
            "query.speed +",
        )

        self.assertEqual(
            failure.status,
            "parser_rejected",
        )

        self.assertIsNotNone(failure.position)

        self.assertEqual(
            failure.occurrence_count,
            2,
        )

        self.assertEqual(
            failure.purpose_counts,
            (
                ("animation_bone_rotation", 1),
                ("entity_initialize", 1),
            ),
        )

    def test_parser_recursion_failure_is_classified_separately(
        self,
    ) -> None:
        self.add_use("deep_expression")
        self.add_use("query.life_time")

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

        self.assertEqual(result.unique_expressions, 2)
        self.assertEqual(result.parsed_unique_expressions, 1)
        self.assertEqual(result.parser_limit_unique_expressions, 1)

        failure = next(
            item
                for item in result.failures
                if item.expression == "deep_expression"
        )

        self.assertEqual(
            failure.status,
            "parser_limit",
        )

        self.assertIsNone(failure.position)


if __name__ == "__main__":
    unittest.main()
