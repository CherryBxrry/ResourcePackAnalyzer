from __future__ import annotations

import re

from dataclasses import dataclass
from typing import Callable, TypeAlias


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Token:
    kind: str
    value: str
    position: int


class MolangSyntaxError(ValueError):
    """Raised when a Molang expression contains unsupported or invalid syntax."""

    def __init__(
        self,
        message: str,
        position: int,
        source: str,
    ) -> None:
        self.message = message
        self.position = position
        self.source = source

        super().__init__(
            f"{message} at character {position}",
        )


_NUMBER_PATTERN = re.compile(
    r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?[fF]?",
)

_STRING_PATTERN = re.compile(
    r"'[^'\r\n]*'",
)

_MULTI_CHARACTER_OPERATORS = (
    "->",
    "&&",
    "||",
    "==",
    "!=",
    ">=",
    "<=",
    "??",
)

_SINGLE_CHARACTER_OPERATORS = {
    "+",
    "-",
    "*",
    "/",
    "%",
    ">",
    "<",
    "!",
    "?",
    ":",
    "=",
    "(",
    ")",
    "[",
    "]",
    "{",
    "}",
    ".",
    ",",
    ";",
}


def tokenize(source: str) -> tuple[Token, ...]:
    """
    Convert a Molang expression into a sequence of tokens.

    Whitespace is ignored, but token positions are retained so that
    syntax errors can identify where they occurred.
    """

    if not isinstance(source, str):
        raise TypeError("Molang source must be a string.")

    tokens: list[Token] = []
    position = 0

    while position < len(source):
        character = source[position]

        # Ignore whitespace.
        if character.isspace():
            position += 1
            continue

        # String literals.
        string_match = _STRING_PATTERN.match(
            source,
            position,
        )

        if string_match is not None:
            value = string_match.group()[1:-1]

            tokens.append(
                Token(
                    kind="STRING",
                    value=value,
                    position=position,
                ),
            )

            position = string_match.end()
            continue

        # Numeric literals.
        number_match = _NUMBER_PATTERN.match(
            source,
            position,
        )

        if number_match is not None:
            value = number_match.group()

            tokens.append(
                Token(
                    kind="NUMBER",
                    value=value,
                    position=position,
                ),
            )

            position = number_match.end()
            continue

        # Identifiers.
        if character.isalpha() or character == "_":
            start = position
            position += 1

            while position < len(source):
                current = source[position]

                if not (
                        current.isalnum()
                        or current == "_"
                ):
                    break

                position += 1

            tokens.append(
                Token(
                    kind="IDENTIFIER",
                    value=source[start:position],
                    position=start,
                ),
            )

            continue

        # Multi-character operators must be checked before
        # single-character operators.
        matched_operator = None

        for operator in _MULTI_CHARACTER_OPERATORS:
            if source.startswith(operator, position):
                matched_operator = operator
                break

        if matched_operator is not None:
            tokens.append(
                Token(
                    kind="OP",
                    value=matched_operator,
                    position=position,
                ),
            )

            position += len(matched_operator)
            continue

        # Single-character operators and punctuation.
        if character in _SINGLE_CHARACTER_OPERATORS:
            tokens.append(
                Token(
                    kind="OP",
                    value=character,
                    position=position,
                ),
            )

            position += 1
            continue

        raise MolangSyntaxError(
            f"Unexpected character {character!r}",
            position,
            source,
        )

    tokens.append(
        Token(
            kind="EOF",
            value="",
            position=len(source),
        ),
    )

    return tuple(tokens)


# ---------------------------------------------------------------------------
# Abstract Syntax Tree
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Literal:
    value: int | float | bool | str


@dataclass(frozen=True, slots=True)
class Identifier:
    name: str


@dataclass(frozen=True, slots=True)
class MemberAccess:
    base: Expression
    property: str


@dataclass(frozen=True, slots=True)
class ArrowAccess:
    """Access an expression through a reference to another entity."""

    base: Expression
    target: Expression


@dataclass(frozen=True, slots=True)
class ArrayAccess:
    array: Expression
    index: Expression


@dataclass(frozen=True, slots=True)
class CallExpression:
    callee: Expression
    arguments: tuple[Expression, ...]


@dataclass(frozen=True, slots=True)
class UnaryExpression:
    operator: str
    operand: Expression


@dataclass(frozen=True, slots=True)
class BinaryExpression:
    left: Expression
    operator: str
    right: Expression


@dataclass(frozen=True, slots=True)
class ConditionalExpression:
    condition: Expression
    if_true: Expression
    if_false: Expression


@dataclass(frozen=True, slots=True)
class AssignmentExpression:
    target: Expression
    value: Expression


@dataclass(frozen=True, slots=True)
class NullCoalescingExpression:
    """Return the left value, or the right value if the left cannot resolve."""

    left: Expression
    right: Expression


@dataclass(frozen=True, slots=True)
class BlockExpression:
    """A scoped sequence of Molang statements."""

    statements: tuple["Statement", ...]


@dataclass(frozen=True, slots=True)
class ReturnStatement:
    """Return a value from the current Molang execution scope."""

    value: Expression


Expression: TypeAlias = (
    Literal
    | Identifier
    | MemberAccess
    | ArrowAccess
    | ArrayAccess
    | CallExpression
    | UnaryExpression
    | BinaryExpression
    | ConditionalExpression
    | AssignmentExpression
    | NullCoalescingExpression
    | BlockExpression
)

Statement: TypeAlias = (
    Expression
    | ReturnStatement
)


@dataclass(frozen=True, slots=True)
class Program:
    """
    A complete Molang expression or sequence of statements.

    Semicolon-separated statements are stored in their original order.
    """

    statements: tuple[Statement, ...]


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class MolangParser:
    """
    Recursive-descent parser for the supported Molang expression syntax.

    This class constructs an AST. It does not evaluate or execute Molang.
    """

    def __init__(self, source: str) -> None:
        self.source = source
        self.tokens = tokenize(source)
        self.position = 0

    def parse(self) -> Program:
        """Parse the complete source string."""

        statements: list[Statement] = []

        if self._current().kind == "EOF":
            self._error("Expected an expression.")

        while self._current().kind != "EOF":
            statement = self._parse_statement()

            statements.append(statement)

            # Semicolon-separated statements.
            if self._match_value(";"):
                if self._current().kind == "EOF":
                    break

                continue

            # Return statements in complex expressions must be
            # terminated by a semicolon.
            if isinstance(statement, ReturnStatement):
                self._error(
                    "Return statements must end with ';'.",
                )

            # A single simple expression may omit its semicolon.
            if self._current().kind != "EOF":
                self._error(
                    "Expected ';' or the end of the expression.",
                )

        return Program(
            statements=tuple(statements),
        )

    def _parse_statement(self) -> Statement:
        """
        Parse one Molang statement.

        Return is recognised as a statement keyword. Everything else
        is parsed as an ordinary expression or block.
        """

        token = self._current()

        if (
                token.kind == "IDENTIFIER"
                and token.value.casefold() == "return"
        ):
            self._advance()

            return ReturnStatement(
                value=self._parse_assignment(),
            )

        return self._parse_assignment()

    # ------------------------------------------------------------------
    # Assignment
    # ------------------------------------------------------------------

    def _parse_assignment(self) -> Expression:
        target = self._parse_null_coalescing()

        if self._current().value == "=":
            if self._current().kind != "OP":
                return target

            if not isinstance(
                    target,
                    (
                            Identifier,
                            MemberAccess,
                            ArrowAccess,
                            ArrayAccess,
                    ),
            ):
                self._error(
                    "Invalid assignment target.",
                )

            self._advance()

            value = self._parse_assignment()

            return AssignmentExpression(
                target=target,
                value=value,
            )

        return target

    def _parse_null_coalescing(self) -> Expression:
        """
        Parse null-coalescing expressions.

        Null coalescing has lower precedence than ternary conditionals.
        Operators at the same precedence are evaluated left-to-right.
        """

        expression = self._parse_conditional()

        while self._match_value("??"):
            right = self._parse_conditional()

            expression = NullCoalescingExpression(
                left=expression,
                right=right,
            )

        return expression

    def _parse_conditional_branch(self) -> Expression:
        """
        Parse a conditional branch.

        Assignment is allowed within a branch, but null coalescing is
        left to the surrounding expression because it has lower
        precedence than the conditional operator.
        """

        target = self._parse_conditional()

        if (
                self._current().kind == "OP"
                and self._current().value == "="
        ):
            if not isinstance(
                    target,
                    (
                            Identifier,
                            MemberAccess,
                            ArrowAccess,
                            ArrayAccess,
                    ),
            ):
                self._error(
                    "Invalid assignment target.",
                )

            self._advance()

            value = self._parse_assignment()

            return AssignmentExpression(
                target=target,
                value=value,
            )

        return target

    # ------------------------------------------------------------------
    # Conditional expressions
    # ------------------------------------------------------------------

    def _parse_conditional(self) -> Expression:
        condition = self._parse_logical_or()

        if self._match_value("?"):
            if_true = self._parse_conditional_branch()

            if self._match_value(":"):
                if_false = self._parse_conditional_branch()

            else:
                # Binary conditional:
                #
                #     condition ? expression
                #
                # It does not have an explicit false branch.
                if_false = Literal(value=0.0)

            return ConditionalExpression(
                condition=condition,
                if_true=if_true,
                if_false=if_false,
            )

        return condition

    def _parse_block(self) -> BlockExpression:
        """
        Parse the contents of a brace-delimited Molang scope.

        The opening brace has already been consumed.

        Statements inside a block must end with semicolons.
        """

        statements: list[Statement] = []

        while not self._match_value("}"):
            if self._current().kind == "EOF":
                self._error(
                    "Expected '}' to close the block.",
                )

            statements.append(
                self._parse_statement(),
            )

            self._expect_value(";")

        return BlockExpression(
            statements=tuple(statements),
        )

    # ------------------------------------------------------------------
    # Binary operator precedence
    #
    # Lowest precedence:
    #     ||
    #     &&
    #     == !=
    #     > >= < <=
    #     + -
    #     * / %
    #
    # Highest precedence:
    # ------------------------------------------------------------------

    def _parse_logical_or(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_logical_and,
            {"||"},
        )

    def _parse_logical_and(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_equality,
            {"&&"},
        )

    def _parse_equality(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_comparison,
            {"==", "!="},
        )

    def _parse_comparison(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_additive,
            {">", ">=", "<", "<="},
        )

    def _parse_additive(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_multiplicative,
            {"+", "-"},
        )

    def _parse_multiplicative(self) -> Expression:
        return self._parse_binary_expression(
            self._parse_unary,
            {"*", "/", "%"},
        )

    def _parse_binary_expression(
        self,
        operand_parser: Callable[[], Expression],
        operators: set[str],
    ) -> Expression:
        expression = operand_parser()

        while (
                self._current().kind == "OP"
                and self._current().value in operators
        ):
            operator = self._advance().value

            right = operand_parser()

            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=right,
            )

        return expression

    # ------------------------------------------------------------------
    # Unary expressions
    # ------------------------------------------------------------------

    def _parse_unary(self) -> Expression:
        if self._current().value in {"!", "-", "+"}:
            operator = self._advance().value

            operand = self._parse_unary()

            return UnaryExpression(
                operator=operator,
                operand=operand,
            )

        return self._parse_arrow()

    def _parse_arrow(self) -> Expression:
        """
        Parse cross-entity arrow access.

        Examples:
            c.owning_entity->v.speed
            v.other_entity->q.is_baby
            v.other_entity->v.location.x

        Arrow accesses bind more tightly than arithmetic and
        comparison operators.
        """

        expression = self._parse_postfix()

        while self._match_value("->"):
            target = self._parse_postfix()

            expression = ArrowAccess(
                base=expression,
                target=target,
            )

        return expression

    # ------------------------------------------------------------------
    # Postfix expressions
    #
    # Supports:
    #     q.property
    #     v.values[0]
    #     math.sin(value)
    #     function()(value)
    # ------------------------------------------------------------------

    def _parse_postfix(self) -> Expression:
        expression = self._parse_primary()

        while True:
            # Property access.
            if self._match_value("."):
                property_name = self._expect_identifier()

                expression = MemberAccess(
                    base=expression,
                    property=property_name,
                )

                continue

            # Array indexing.
            if self._match_value("["):
                index = self._parse_assignment()

                self._expect_value("]")

                expression = ArrayAccess(
                    array=expression,
                    index=index,
                )

                continue

            # Function calls.
            if self._match_value("("):
                arguments: list[Expression] = []

                if not self._match_value(")"):
                    while True:
                        arguments.append(
                            self._parse_assignment(),
                        )

                        if self._match_value(")"):
                            break

                        self._expect_value(",")

                expression = CallExpression(
                    callee=expression,
                    arguments=tuple(arguments),
                )

                continue

            break

        return expression

    # ------------------------------------------------------------------
    # Primary expressions
    # ------------------------------------------------------------------

    def _parse_primary(self) -> Expression:
        token = self._current()

        # Numeric literals.
        if token.kind == "STRING":
            self._advance()

            return Literal(value=token.value)

        # Numeric literals.
        if token.kind == "NUMBER":
            self._advance()

            numeric_value = token.value

            has_float_suffix = (
                numeric_value[-1:].casefold() == "f"
            )

            if has_float_suffix:
                numeric_value = numeric_value[:-1]

            if (
                    has_float_suffix
                    or "." in numeric_value
                    or "e" in numeric_value.casefold()
            ):
                value: int | float = float(numeric_value)

            else:
                value = int(numeric_value)

            return Literal(value=value)

        # Identifiers and boolean literals.
        if token.kind == "IDENTIFIER":
            self._advance()

            keyword = token.value.casefold()

            if keyword == "true":
                return Literal(value=True)

            if keyword == "false":
                return Literal(value=False)

            return Identifier(
                name=token.value,
            )

        # Brace-delimited scopes.
        if self._match_value("{"):
            return self._parse_block()

        # Parenthesised expressions.
        if self._match_value("("):
            expression = self._parse_assignment()

            self._expect_value(")")

            return expression

        self._error("Expected a number, identifier or parenthesised expression.")

    # ------------------------------------------------------------------
    # Token helpers
    # ------------------------------------------------------------------

    def _current(self) -> Token:
        return self.tokens[self.position]

    def _advance(self) -> Token:
        token = self._current()

        if token.kind != "EOF":
            self.position += 1

        return token

    def _match_value(self, value: str) -> bool:
        token = self._current()

        if token.kind == "OP" and token.value == value:
            self._advance()
            return True

        return False

    def _expect_value(self, value: str) -> None:
        if not self._match_value(value):
            self._error(
                f"Expected {value!r}.",
            )

    def _expect_identifier(self) -> str:
        token = self._current()

        if token.kind != "IDENTIFIER":
            self._error("Expected an identifier.")

        self._advance()

        return token.value

    def _error(self, message: str) -> None:
        token = self._current()

        raise MolangSyntaxError(
            message,
            token.position,
            self.source,
        )


# ---------------------------------------------------------------------------
# Public parsing function
# ---------------------------------------------------------------------------

def parse_molang(source: str) -> Program:
    """
    Parse a Molang expression and return its abstract syntax tree.
    """

    return MolangParser(source).parse()


# ---------------------------------------------------------------------------
# Expression formatting
# ---------------------------------------------------------------------------

def _format_postfix_base(expression: Expression) -> str:
    """
    Format an expression used as the base of member access,
    array access or a function call.
    """

    formatted = format_expression(expression)

    if isinstance(
            expression,
            (
                    Identifier,
                    MemberAccess,
                    ArrowAccess,
                    ArrayAccess,
                    CallExpression,
            ),
    ):
        return formatted

    return f"({formatted})"


def _format_statement(statement: Statement) -> str:
    """Format one Molang statement."""

    if isinstance(statement, ReturnStatement):
        return (
            f"return "
            f"{format_expression(statement.value)};"
        )

    return f"{format_expression(statement)};"


def format_expression(
    expression: Expression | ReturnStatement,
) -> str:
    """
    Convert a parsed Molang expression back into readable text.

    Compound expressions are parenthesised where necessary so that
    their structure remains unambiguous in diagnostic output.

    This function formats an AST; it does not evaluate Molang.
    """

    if isinstance(expression, ReturnStatement):
        return (
            f"return "
            f"{format_expression(expression.value)}"
        )

    if isinstance(expression, BlockExpression):
        if not expression.statements:
            return "{}"

        statements = " ".join(
            _format_statement(statement)
                for statement in expression.statements
        )

        return f"{{ {statements} }}"

    if isinstance(expression, Literal):
        value = expression.value

        if isinstance(value, bool):
            return "true" if value else "false"

        if isinstance(value, str):
            return f"'{value}'"

        return repr(value)

    if isinstance(expression, Identifier):
        return expression.name

    if isinstance(expression, MemberAccess):
        base = _format_postfix_base(expression.base)

        return f"{base}.{expression.property}"

    if isinstance(expression, ArrowAccess):
        base = _format_postfix_base(expression.base)
        target = format_expression(expression.target)

        return f"{base}->{target}"

    if isinstance(expression, ArrayAccess):
        array = _format_postfix_base(expression.array)
        index = format_expression(expression.index)

        return f"{array}[{index}]"

    if isinstance(expression, CallExpression):
        callee = _format_postfix_base(expression.callee)

        arguments = ", ".join(
            format_expression(argument)
                for argument in expression.arguments
        )

        return f"{callee}({arguments})"

    if isinstance(expression, UnaryExpression):
        operand = format_expression(expression.operand)

        if isinstance(
                expression.operand,
                (
                        UnaryExpression,
                        BinaryExpression,
                        ConditionalExpression,
                        AssignmentExpression,
                        NullCoalescingExpression,
                ),
        ):
            operand = f"({operand})"

        return f"{expression.operator}{operand}"

    if isinstance(expression, BinaryExpression):
        left = format_expression(expression.left)
        right = format_expression(expression.right)

        return f"({left} {expression.operator} {right})"

    if isinstance(expression, NullCoalescingExpression):
        left = format_expression(expression.left)
        right = format_expression(expression.right)

        return f"({left} ?? {right})"

    if isinstance(expression, ConditionalExpression):
        condition = format_expression(expression.condition)
        if_true = format_expression(expression.if_true)
        if_false = format_expression(expression.if_false)

        return f"({condition} ? {if_true} : {if_false})"

    if isinstance(expression, AssignmentExpression):
        target = format_expression(expression.target)
        value = format_expression(expression.value)

        return f"({target} = {value})"

    raise TypeError(
        f"Unsupported Molang expression type: "
        f"{type(expression).__name__}",
    )
