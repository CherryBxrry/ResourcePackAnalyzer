import unittest

from resource_pack_analyzer.parsers.molang import (
    ArrowAccess,
    ArrayAccess,
    AssignmentExpression,
    BinaryExpression,
    BlockExpression,
    CallExpression,
    ConditionalExpression,
    Identifier,
    Literal,
    MemberAccess,
    MolangSyntaxError,
    NullCoalescingExpression,
    ReturnStatement,
    UnaryExpression,
    format_expression,
    parse_molang,
    tokenize,
)


class TestMolangTokenizer(unittest.TestCase):

    def test_tokenizes_identifiers_and_operators(self) -> None:
        tokens = tokenize(
            "q.speed >= 0.01 && !v.ready",
        )

        self.assertEqual(
            [
                (token.kind, token.value)
                for token in tokens
            ],
            [
                ("IDENTIFIER", "q"),
                ("OP", "."),
                ("IDENTIFIER", "speed"),
                ("OP", ">="),
                ("NUMBER", "0.01"),
                ("OP", "&&"),
                ("OP", "!"),
                ("IDENTIFIER", "v"),
                ("OP", "."),
                ("IDENTIFIER", "ready"),
                ("EOF", ""),
            ],
        )

    def test_rejects_unexpected_characters(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            tokenize("q.speed @ 1")


class TestMolangParser(unittest.TestCase):

    def test_parses_numeric_and_boolean_literals(self) -> None:
        self.assertEqual(
            parse_molang("10").statements,
            (Literal(value=10),),
        )

        self.assertEqual(
            parse_molang("0.01").statements,
            (Literal(value=0.01),),
        )

        self.assertEqual(
            parse_molang("true").statements,
            (Literal(value=True),),
        )

        self.assertEqual(
            parse_molang("false").statements,
            (Literal(value=False),),
        )

    def test_parses_query_and_variable_identifiers(self) -> None:
        query = parse_molang(
            "q.is_on_ground",
        ).statements[0]

        variable = parse_molang(
            "v.speed",
        ).statements[0]

        self.assertIsInstance(query, MemberAccess)
        self.assertIsInstance(query.base, Identifier)
        self.assertEqual(query.base.name, "q")
        self.assertEqual(query.property, "is_on_ground")

        self.assertIsInstance(variable, MemberAccess)
        self.assertEqual(variable.base.name, "v")
        self.assertEqual(variable.property, "speed")

    def test_parses_arithmetic_operator_precedence(self) -> None:
        expression = parse_molang(
            "1 + 2 * 3",
        ).statements[0]

        self.assertIsInstance(
            expression,
            BinaryExpression,
        )
        self.assertEqual(expression.operator, "+")

        self.assertIsInstance(
            expression.left,
            Literal,
        )
        self.assertEqual(expression.left.value, 1)

        self.assertIsInstance(
            expression.right,
            BinaryExpression,
        )
        self.assertEqual(expression.right.operator, "*")

    def test_parses_logical_and_comparison_precedence(self) -> None:
        expression = parse_molang(
            "q.is_on_ground && q.speed > 0.01",
        ).statements[0]

        self.assertIsInstance(
            expression,
            BinaryExpression,
        )
        self.assertEqual(expression.operator, "&&")

        self.assertIsInstance(
            expression.right,
            BinaryExpression,
        )
        self.assertEqual(expression.right.operator, ">")

    def test_parses_unary_operators(self) -> None:
        expression = parse_molang(
            "!q.is_ready && -v.speed > 0",
        ).statements[0]

        self.assertIsInstance(
            expression,
            BinaryExpression,
        )
        self.assertEqual(expression.operator, "&&")

        self.assertIsInstance(
            expression.left,
            UnaryExpression,
        )
        self.assertEqual(expression.left.operator, "!")

        self.assertIsInstance(
            expression.right,
            BinaryExpression,
        )
        self.assertIsInstance(
            expression.right.left,
            UnaryExpression,
        )
        self.assertEqual(
            expression.right.left.operator,
            "-",
        )

    def test_parses_ternary_expression(self) -> None:
        expression = parse_molang(
            "q.is_moving ? geometry.walking : geometry.idle",
        ).statements[0]

        self.assertIsInstance(
            expression,
            ConditionalExpression,
        )

        self.assertIsInstance(
            expression.condition,
            MemberAccess,
        )

        self.assertIsInstance(
            expression.if_true,
            MemberAccess,
        )
        self.assertEqual(
            expression.if_true.property,
            "walking",
        )

        self.assertIsInstance(
            expression.if_false,
            MemberAccess,
        )
        self.assertEqual(
            expression.if_false.property,
            "idle",
        )

    def test_ternary_expression_is_right_associative(self) -> None:
        expression = parse_molang(
            "q.first ? 1 : q.second ? 2 : 3",
        ).statements[0]

        self.assertIsInstance(
            expression,
            ConditionalExpression,
        )

        self.assertIsInstance(
            expression.if_false,
            ConditionalExpression,
        )

    def test_parses_function_calls(self) -> None:
        expression = parse_molang(
            "math.sin(q.life_time)",
        ).statements[0]

        self.assertIsInstance(
            expression,
            CallExpression,
        )

        self.assertIsInstance(
            expression.callee,
            MemberAccess,
        )

        self.assertEqual(
            expression.callee.property,
            "sin",
        )

        self.assertEqual(
            len(expression.arguments),
            1,
        )

        self.assertIsInstance(
            expression.arguments[0],
            MemberAccess,
        )

    def test_parses_function_calls_with_multiple_arguments(self) -> None:
        expression = parse_molang(
            "math.clamp(v.speed, 0, 1)",
        ).statements[0]

        self.assertIsInstance(
            expression,
            CallExpression,
        )

        self.assertEqual(
            len(expression.arguments),
            3,
        )

    def test_parses_array_access(self) -> None:
        expression = parse_molang(
            "v.values[0]",
        ).statements[0]

        self.assertIsInstance(
            expression,
            ArrayAccess,
        )

        self.assertIsInstance(
            expression.array,
            MemberAccess,
        )

        self.assertIsInstance(
            expression.index,
            Literal,
        )

        self.assertEqual(
            expression.index.value,
            0,
        )

    def test_parses_assignments(self) -> None:
        expression = parse_molang(
            "v.speed = 1",
        ).statements[0]

        self.assertIsInstance(
            expression,
            AssignmentExpression,
        )

        self.assertIsInstance(
            expression.target,
            MemberAccess,
        )

        self.assertEqual(
            expression.target.property,
            "speed",
        )

        self.assertEqual(
            expression.value,
            Literal(value=1),
        )

    def test_parses_multiple_semicolon_separated_expressions(self) -> None:
        program = parse_molang(
            "v.speed = 1; v.weight = 2;",
        )

        self.assertEqual(
            len(program.statements),
            2,
        )

        self.assertIsInstance(
            program.statements[0],
            AssignmentExpression,
        )

        self.assertIsInstance(
            program.statements[1],
            AssignmentExpression,
        )

    def test_parses_parenthesised_expressions(self) -> None:
        expression = parse_molang(
            "(1 + 2) * 3",
        ).statements[0]

        self.assertIsInstance(
            expression,
            BinaryExpression,
        )
        self.assertEqual(expression.operator, "*")

        self.assertIsInstance(
            expression.left,
            BinaryExpression,
        )
        self.assertEqual(expression.left.operator, "+")

    def test_rejects_invalid_assignment_targets(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            parse_molang("1 = 2")

    def test_rejects_missing_binary_operand(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            parse_molang("q.speed &&")

    def test_rejects_missing_closing_parenthesis(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            parse_molang("(q.speed + 1")

    def test_rejects_empty_expressions(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            parse_molang("")

    def test_parses_string_literals(self) -> None:
        expression = parse_molang(
            "'minecraft:pig'",
        ).statements[0]

        self.assertEqual(
            expression,
            Literal(value="minecraft:pig"),
        )

    def test_preserves_string_literal_case(self) -> None:
        expression = parse_molang(
            "'Minecraft:Pig'",
        ).statements[0]

        self.assertEqual(
            expression,
            Literal(value="Minecraft:Pig"),
        )

    def test_parses_empty_string(self) -> None:
        expression = parse_molang(
            "''",
        ).statements[0]

        self.assertEqual(
            expression,
            Literal(value=""),
        )

    def test_parses_function_calls_with_string_arguments(self) -> None:
        expression = parse_molang(
            "q.is_name_any('minecraft:pig')",
        ).statements[0]

        self.assertIsInstance(
            expression,
            CallExpression,
        )

        self.assertEqual(
            expression.arguments,
            (Literal(value="minecraft:pig"),),
        )

    def test_parses_string_comparisons(self) -> None:
        expression = parse_molang(
            "q.get_equipped_item_name('main_hand') == 'diamond'",
        ).statements[0]

        self.assertIsInstance(
            expression,
            BinaryExpression,
        )
        self.assertEqual(
            expression.operator,
            "==",
        )

    def test_boolean_keywords_are_case_insensitive(self) -> None:
        self.assertEqual(
            parse_molang("TRUE").statements,
            (Literal(value=True),),
        )

        self.assertEqual(
            parse_molang("FALSE").statements,
            (Literal(value=False),),
        )

    def test_parses_binary_conditional_expression(self) -> None:
        expression = parse_molang(
            "q.is_baby ? Geometry.baby",
        ).statements[0]

        self.assertIsInstance(
            expression,
            ConditionalExpression,
        )

        self.assertEqual(
            expression.if_false,
            Literal(value=0.0),
        )

    def test_parses_block_return_inside_binary_conditional(self) -> None:
        statement = parse_molang(
            "q.enabled ? { return Geometry.default; };",
        ).statements[0]

        self.assertIsInstance(
            statement,
            ConditionalExpression,
        )

        self.assertIsInstance(
            statement.if_true,
            BlockExpression,
        )

        self.assertEqual(
            statement.if_true.statements,
            (
                ReturnStatement(
                    value=MemberAccess(
                        base=Identifier(name="Geometry"),
                        property="default",
                    ),
                ),
            ),
        )

        self.assertEqual(
            statement.if_false,
            Literal(value=0.0),
        )

    def test_parses_sequential_conditional_returns(self) -> None:
        program = parse_molang(
            (
                "q.first ? { return Geometry.first; };"
                "q.second ? { return Geometry.second; };"
                "return Geometry.default;"
            ),
        )

        self.assertEqual(
            len(program.statements),
            3,
        )

        self.assertIsInstance(
            program.statements[0],
            ConditionalExpression,
        )

        self.assertIsInstance(
            program.statements[0].if_true,
            BlockExpression,
        )

        self.assertIsInstance(
            program.statements[1],
            ConditionalExpression,
        )

        self.assertIsInstance(
            program.statements[2],
            ReturnStatement,
        )

    def test_parses_null_coalescing(self) -> None:
        expression = parse_molang(
            "v.value ?? 0",
        ).statements[0]

        self.assertIsInstance(
            expression,
            NullCoalescingExpression,
        )

        self.assertEqual(
            expression.left,
            MemberAccess(
                base=Identifier(name="v"),
                property="value",
            ),
        )

        self.assertEqual(
            expression.right,
            Literal(value=0),
        )

    def test_null_coalescing_has_lower_precedence_than_ternary(
        self,
    ) -> None:
        expression = parse_molang(
            "q.enabled ? 1 : 0 ?? 2",
        ).statements[0]

        self.assertIsInstance(
            expression,
            NullCoalescingExpression,
        )

        self.assertIsInstance(
            expression.left,
            ConditionalExpression,
        )

    def test_tokenizes_arrow_operator(self) -> None:
        tokens = tokenize(
            "c.owning_entity->v.shnqjb",
        )

        self.assertEqual(
            [
                (token.kind, token.value)
                for token in tokens
            ],
            [
                ("IDENTIFIER", "c"),
                ("OP", "."),
                ("IDENTIFIER", "owning_entity"),
                ("OP", "->"),
                ("IDENTIFIER", "v"),
                ("OP", "."),
                ("IDENTIFIER", "shnqjb"),
                ("EOF", ""),
            ],
        )

    def test_parses_arrow_access_with_member_paths(self) -> None:
        expression = parse_molang(
            "c.owning_entity->v.test.a.b",
        ).statements[0]

        self.assertIsInstance(
            expression,
            ArrowAccess,
        )

        self.assertIsInstance(
            expression.base,
            MemberAccess,
        )

        self.assertEqual(
            expression.base.property,
            "owning_entity",
        )

        self.assertIsInstance(
            expression.target,
            MemberAccess,
        )

        self.assertEqual(
            expression.target.property,
            "b",
        )

        self.assertEqual(
            expression.target.base.property,
            "a",
        )

    def test_parses_assignment_through_arrow_access(self) -> None:
        expression = parse_molang(
            "v.pigpig->v.test.a.b.c = 1.23",
        ).statements[0]

        self.assertIsInstance(
            expression,
            AssignmentExpression,
        )

        self.assertIsInstance(
            expression.target,
            ArrowAccess,
        )

        self.assertEqual(
            expression.value,
            Literal(value=1.23),
        )

        self.assertEqual(
            format_expression(expression),
            "(v.pigpig->v.test.a.b.c = 1.23)",
        )

    def test_parses_arrow_access_inside_arithmetic(self) -> None:
        expression = parse_molang(
            "v.offset = -20.0 + c.owning_entity->v.offset",
        ).statements[0]

        self.assertIsInstance(
            expression,
            AssignmentExpression,
        )

        self.assertIsInstance(
            expression.value,
            BinaryExpression,
        )

        self.assertEqual(
            expression.value.operator,
            "+",
        )

        self.assertIsInstance(
            expression.value.right,
            ArrowAccess,
        )

    def test_parses_float_suffixes(self) -> None:
        cases = [
            ("2.0f", 2.0),
            ("2.0F", 2.0),
            ("1f", 1.0),
            ("1F", 1.0),
            ("0.2f", 0.2),
            ("1e-3f", 0.001),
        ]

        for source, expected in cases:
            with self.subTest(source=source):
                expression = parse_molang(
                    source,
                ).statements[0]

                self.assertEqual(
                    expression,
                    Literal(value=expected),
                )

                self.assertIsInstance(
                    expression.value,
                    float,
                )

    def test_rejects_unknown_numeric_suffixes(self) -> None:
        with self.assertRaises(MolangSyntaxError):
            parse_molang("1.0x")


class TestMolangFormatter(unittest.TestCase):

    def test_formats_simple_and_postfix_expressions(self) -> None:
        cases = [
            ("q", "q"),
            ("q.is_baby", "q.is_baby"),
            ("'minecraft:pig'", "'minecraft:pig'"),
            (
                "array.models[q.variant]",
                "array.models[q.variant]",
            ),
            (
                "math.clamp(v.speed, 0, 1)",
                "math.clamp(v.speed, 0, 1)",
            ),
            (
                "!q.is_sheared",
                "!q.is_sheared",
            ),
        ]

        for source, expected in cases:
            with self.subTest(source=source):
                expression = parse_molang(source).statements[0]

                self.assertEqual(
                    format_expression(expression),
                    expected,
                )

    def test_formats_compound_expressions(self) -> None:
        cases = [
            (
                "q.is_baby && q.is_sheared",
                "(q.is_baby && q.is_sheared)",
            ),
            (
                "q.is_baby ? Geometry.baby : Geometry.default",
                "(q.is_baby ? Geometry.baby : Geometry.default)",
            ),
            (
                "v.speed = 1",
                "(v.speed = 1)",
            ),
            (
                "q.is_baby ? Geometry.baby",
                "(q.is_baby ? Geometry.baby : 0.0)",
            ),
        ]

        for source, expected in cases:
            with self.subTest(source=source):
                expression = parse_molang(source).statements[0]

                self.assertEqual(
                    format_expression(expression),
                    expected,
                )

    def test_formats_null_coalescing(self) -> None:
        expression = parse_molang(
            "v.value ?? 0",
        ).statements[0]

        self.assertEqual(
            format_expression(expression),
            "(v.value ?? 0)",
        )

    def test_formats_return_blocks(self) -> None:
        expression = parse_molang(
            "q.enabled ? { return Geometry.default; };",
        ).statements[0]

        self.assertEqual(
            format_expression(expression.if_true),
            "{ return Geometry.default; }",
        )

    def test_formats_arrow_access(self) -> None:
        expression = parse_molang(
            "c.owning_entity->v.test.a.b",
        ).statements[0]

        self.assertEqual(
            format_expression(expression),
            "c.owning_entity->v.test.a.b",
        )


if __name__ == "__main__":
    unittest.main()
