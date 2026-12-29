"""Tests for JSONC comment stripping and parsing."""

import json
import unittest

from resource_pack_analyzer.parsers import (
    loads_jsonc,
    strip_json_comments,
)


class TestJSONCParsing(unittest.TestCase):

    def test_strips_line_comments(self) -> None:
        source = """
        {
            // Entity identifier
            "identifier": "minecraft:pig"
        }
        """

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {
                "identifier": "minecraft:pig",
            },
        )

    def test_strips_block_comments(self) -> None:
        source = """
        {
            /* Resource metadata */
            "identifier": "minecraft:pig"
        }
        """

        result = loads_jsonc(source)

        self.assertEqual(
            result["identifier"],
            "minecraft:pig",
        )

    def test_strips_inline_comments_between_tokens(self) -> None:
        source = (
            '{"first": 1, /* comment */ "second": 2}'
        )

        self.assertEqual(
            loads_jsonc(source),
            {
                "first": 1,
                "second": 2,
            },
        )

    def test_preserves_comment_markers_inside_strings(self) -> None:
        source = (
            '{"url": "https://example.com/a//b"}'
        )

        self.assertEqual(
            loads_jsonc(source),
            {
                "url": "https://example.com/a//b",
            },
        )

    def test_preserves_block_comment_markers_inside_strings(self) -> None:
        source = (
            '{"text": "this is not /* a comment */"}'
        )

        self.assertEqual(
            loads_jsonc(source),
            {
                "text": "this is not /* a comment */",
            },
        )

    def test_handles_escaped_quotes(self) -> None:
        source = (
            r'{"text": "a quote: \" // not a comment"}'
        )

        self.assertEqual(
            loads_jsonc(source)["text"],
            'a quote: " // not a comment',
        )

    def test_preserves_source_length(self) -> None:
        source = """
        {
            // Comment
            "value": 1 /* inline */
        }
        """

        stripped = strip_json_comments(source)

        self.assertEqual(
            len(stripped),
            len(source),
        )

    def test_preserves_newline_positions(self) -> None:
        source = (
            "{\n"
            "// Comment\n"
            '"value": 1\n'
            "}"
        )

        stripped = strip_json_comments(source)

        self.assertEqual(
            [i for i, char in enumerate(source) if char == "\n"],
            [i for i, char in enumerate(stripped) if char == "\n"],
        )

    def test_rejects_unterminated_block_comment(self) -> None:
        with self.assertRaises(json.JSONDecodeError):
            loads_jsonc(
                '{"value": 1 /* unfinished',
            )

    def test_rejects_invalid_json(self) -> None:
        with self.assertRaises(json.JSONDecodeError):
            loads_jsonc(
                '{"value": }',
            )

    def test_does_not_accept_trailing_commas(self) -> None:
        with self.assertRaises(json.JSONDecodeError):
            loads_jsonc(
                '{"value": 1,}',
            )

    def test_handles_line_comment_at_end_of_file(self) -> None:
        source = (
            '{"value": 1} // trailing comment'
        )

        self.assertEqual(
            loads_jsonc(source),
            {
                "value": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
