import json


def strip_json_comments(source: str) -> str:
    """Remove JSONC comments without modifying quoted strings."""

    result = []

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

        # Inside a single-line comment.
        if in_line_comment:
            if character in "\r\n":
                result.append(character)
                in_line_comment = False
            else:
                result.append(" ")

            position += 1
            continue

        # Inside a multi-line comment.
        if in_block_comment:
            if character == "*" and next_character == "/":
                result.extend((" ", " "))
                position += 2
                in_block_comment = False
                continue

            # Preserve line positions.
            result.append(
                character if character in "\r\n" else " ",
            )

            position += 1
            continue

        # Inside a JSON string.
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

        # Start of a JSON string.
        if character == '"':
            in_string = True
            result.append(character)
            position += 1
            continue

        # Start of a single-line comment.
        if character == "/" and next_character == "/":
            result.extend((" ", " "))
            position += 2
            in_line_comment = True
            continue

        # Start of a multi-line comment.
        if character == "/" and next_character == "*":
            result.extend((" ", " "))
            position += 2
            in_block_comment = True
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
    """Parse JSON with support for standard JSONC comments."""

    return json.loads(strip_json_comments(source))
