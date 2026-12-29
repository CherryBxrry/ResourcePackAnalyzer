"""JSONC parsing utilities."""

from __future__ import annotations

import json


def strip_json_comments(source: str) -> str:
    """
    Strip line and block comments from JSONC.

    String literals are preserved, including comment markers
    contained inside those strings.

    The output has the same length as the input, and newline
    positions are preserved. This allows JSONDecodeError positions
    to remain useful for the original document.
    """

    result: list[str] = []

    in_string = False
    escaped = False

    in_line_comment = False
    in_block_comment = False

    position = 0

    while position < len(source):
        character = source[position]

        next_character = (
            source[position + 1]
            if position + 1 < len(source)
            else ""
        )

        # -----------------------------------------------------
        # Single-line comments
        # -----------------------------------------------------

        if in_line_comment:
            if character in "\r\n":
                result.append(character)
                in_line_comment = False
            else:
                result.append(" ")

            position += 1
            continue

        # -----------------------------------------------------
        # Multi-line comments
        # -----------------------------------------------------

        if in_block_comment:
            if character == "*" and next_character == "/":
                result.extend((" ", " "))
                in_block_comment = False
                position += 2
                continue

            result.append(
                character if character in "\r\n" else " ",
            )

            position += 1
            continue

        # -----------------------------------------------------
        # String literals
        # -----------------------------------------------------

        if in_string:
            result.append(character)

            if escaped:
                escaped = False

            elif character == "\\":
                escaped = True

            elif character == '"':
                in_string = False

            position += 1
            continue

        if character == '"':
            result.append(character)
            in_string = True
            position += 1
            continue

        # -----------------------------------------------------
        # Comment starts
        # -----------------------------------------------------

        if character == "/" and next_character == "/":
            result.extend((" ", " "))
            in_line_comment = True
            position += 2
            continue

        if character == "/" and next_character == "*":
            result.extend((" ", " "))
            in_block_comment = True
            position += 2
            continue

        result.append(character)
        position += 1

    if in_block_comment:
        raise json.JSONDecodeError(
            "Unterminated block comment",
            source,
            len(source),
        )

    return "".join(result)


def loads_jsonc(source: str):
    """Parse a JSON document containing standard JSONC comments."""

    return json.loads(
        strip_json_comments(source),
    )
