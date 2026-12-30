"""
Tests for Sikhar Optimizer Pass (constant folding, dead branch & unreachable code elimination).
"""

import unittest

from sikhar.lexer.lexer import Lexer
from sikhar.parser.parser import Parser
from sikhar.vm.compiler import Compiler
from sikhar.vm.opcodes import OpCode
from sikhar.vm.optimizer import optimize_program
from sikhar.vm.vm import VM


def parse(code: str):
    tokens = Lexer(code, "<test>").tokenize()
    return Parser(tokens, code, "<test>").parse()


class TestOptimizer(unittest.TestCase):
    def test_constant_folding_eliminates_op_add_and_mul(self):
        ast = parse("rakha x = 2 + 3 * 4\ndekha x\n")
        opt_ast, stats = optimize_program(ast)
        self.assertGreaterEqual(stats["constants_folded"], 2)

        chunk_opt = Compiler("<test>").compile(opt_ast, optimize=False)
        self.assertNotIn(OpCode.OP_ADD, chunk_opt.code)
        self.assertNotIn(OpCode.OP_MULTIPLY, chunk_opt.code)

        out: list[str] = []
        VM(filename="<test>", output_fn=out.append).run(chunk_opt)
        self.assertEqual(out, ["14"])

    def test_division_by_zero_not_folded_away(self):
        ast = parse("rakha x = 10 / 0\n")
        _, stats = optimize_program(ast)
        self.assertEqual(stats["constants_folded"], 0)

    def test_dead_branch_and_while_false_eliminated(self):
        code = """
yadi sacho {
    dekha "yes"
} natra {
    dekha "no"
}
jaba jutho {
    dekha "never"
}
"""
        ast = parse(code)
        opt_ast, stats = optimize_program(ast)
        self.assertEqual(stats["branches_eliminated"], 2)

        chunk = Compiler("<test>").compile(opt_ast, optimize=False)
        out: list[str] = []
        VM(filename="<test>", output_fn=out.append).run(chunk)
        self.assertEqual(out, ["yes"])

    def test_unreachable_code_after_return_removed(self):
        code = """
kaam demo() {
    farka 42
    dekha "unreachable"
    rakha dead = 99
}
dekha demo()
"""
        ast = parse(code)
        opt_ast, stats = optimize_program(ast)
        self.assertEqual(stats["dead_stmts_removed"], 2)

        chunk = Compiler("<test>").compile(opt_ast, optimize=False)
        out: list[str] = []
        VM(filename="<test>", output_fn=out.append).run(chunk)
        self.assertEqual(out, ["42"])


if __name__ == "__main__":
    unittest.main()
