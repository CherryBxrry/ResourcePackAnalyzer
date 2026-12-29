import json
import unittest

from resource_pack_analyzer.parsers.jsonc import (
    loads_jsonc,
    strip_json_comments,
)


class TestJSONCCommentStripping(unittest.TestCase):

    def test_strips_line_comments(self) -> None:
        source = """
        {
            // This is a comment.
            "enabled": true
        }
        """

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {"enabled": True},
        )

    def test_strips_block_comments(self) -> None:
        source = """
        {
            /*
             * This is a multiline comment.
             */
            "enabled": true
        }
        """

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {"enabled": True},
        )

    def test_strips_inline_comments_between_tokens(self) -> None:
        source = """
        {
            "first": /* comment */ 1,
            "second": 2 // comment
        }
        """

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {
                "first": 1,
                "second": 2,
            },
        )

    def test_preserves_comment_markers_inside_strings(self) -> None:
        source = r'''
        {
            "url": "https://example.com/path",
            "line": "// this is string content",
            "block": "/* this is string content */"
        }
        '''

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {
                "url": "https://example.com/path",
                "line": "// this is string content",
                "block": "/* this is string content */",
            },
        )

    def test_handles_escaped_quotes_inside_strings(self) -> None:
        source = r'{"text": "say \"hello\" // still part of the string"}'

        result = loads_jsonc(source)

        self.assertEqual(
            result["text"],
            'say "hello" // still part of the string',
        )

    def test_handles_line_comment_at_end_of_file(self) -> None:
        source = '{"enabled": true} // final comment'

        result = loads_jsonc(source)

        self.assertEqual(
            result,
            {"enabled": True},
        )

    def test_preserves_source_length(self) -> None:
        source = (
            '{\n'
            '  // line comment\n'
            '  "value": 1, /* block comment */\n'
            '  "enabled": true\n'
            '}'
        )

        cleaned = strip_json_comments(source)

        self.assertEqual(
            len(cleaned),
            len(source),
        )

    def test_preserves_newline_positions(self) -> None:
        source = (
            '{\r\n'
            '  // comment\r\n'
            '  "value": 1 /* comment\r\n'
            '  continued */\r\n'
            '}'
        )

        cleaned = strip_json_comments(source)

        self.assertEqual(
            cleaned.count("\n"),
            source.count("\n"),
        )

        self.assertEqual(
            cleaned.count("\r"),
            source.count("\r"),
        )

        self.assertEqual(
            loads_jsonc(source),
            {"value": 1},
        )

    def test_rejects_unterminated_block_comment(self) -> None:
        source = '{"value": 1 /* unfinished comment'

        with self.assertRaises(json.JSONDecodeError) as context:
            loads_jsonc(source)

        self.assertIn(
            "Unterminated block comment",
            context.exception.msg,
        )

    def test_does_not_accept_trailing_commas(self) -> None:
        source = """
        {
            "values": [1, 2,],
            // A comment does not make trailing commas valid.
        }
        """

        with self.assertRaises(json.JSONDecodeError):
            loads_jsonc(source)

    def test_rejects_invalid_json_after_comment_stripping(self) -> None:
        source = """
        {
            "enabled": true
            "value": 10
        }
        """

        with self.assertRaises(json.JSONDecodeError):
            loads_jsonc(source)


if __name__ == "__main__":
    unittest.main()
