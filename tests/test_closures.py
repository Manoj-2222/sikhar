"""
Tests for Lexical Closures & Upvalues (VM + AST Interpreter Parity).
"""

import unittest

from sikhar.errors.error_types import SikharCompileError
from sikhar.interpreter.interpreter import Interpreter
from sikhar.lexer.lexer import Lexer
from sikhar.parser.parser import Parser
from sikhar.vm.compiler import Compiler
from sikhar.vm.disassembler import Disassembler
from sikhar.vm.serializer import deserialize_chunk, serialize_chunk
from sikhar.vm.vm import VM


def run_ast(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    interp = Interpreter(source=code, filename="<test>", output_fn=outputs.append)
    interp.interpret(ast)
    return outputs


def run_vm(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    chunk = Compiler("<test>").compile(ast)
    vm = VM(source=code, filename="<test>", output_fn=outputs.append)
    vm.run(chunk)
    return outputs


def run_vm_via_skc(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    chunk = Compiler("<test>").compile(ast)
    raw = serialize_chunk(chunk)
    loaded = deserialize_chunk(raw, "<test.skc>")
    vm = VM(source=code, filename="<test.skc>", output_fn=outputs.append)
    vm.run(loaded)
    return outputs


class TestLexicalClosures(unittest.TestCase):
    def assertParity(self, code: str, expected: list[str]) -> None:
        ast_out = run_ast(code)
        vm_out = run_vm(code)
        self.assertEqual(ast_out, expected, "AST interpreter mismatch")
        self.assertEqual(vm_out, expected, "Bytecode VM mismatch")
        self.assertEqual(ast_out, vm_out, "AST vs VM parity mismatch")

    def test_basic_adder_closure(self):
        code = """
kaam make_adder(x) {
    farka kaam(y) {
        farka x + y
    }
}
rakha add5 = make_adder(5)
rakha add10 = make_adder(10)
dekha add5(3)
dekha add10(3)
dekha add5(20)
"""
        self.assertParity(code, ["8", "13", "25"])

    def test_mutable_counter_closure(self):
        code = """
kaam make_counter() {
    rakha count = 0
    farka kaam() {
        badla count = count + 1
        farka count
    }
}
rakha c1 = make_counter()
rakha c2 = make_counter()
dekha c1()
dekha c1()
dekha c2()
dekha c1()
"""
        self.assertParity(code, ["1", "2", "1", "3"])

    def test_shared_upvalue_between_siblings(self):
        code = """
kaam make_box(initial) {
    rakha value = initial
    kaam inc() {
        badla value = value + 1
        farka value
    }
    kaam get() {
        farka value
    }
    farka {"inc": inc, "get": get}
}
rakha b = make_box(10)
dekha b["get"]()
dekha b["inc"]()
dekha b["inc"]()
dekha b["get"]()
"""
        self.assertParity(code, ["10", "11", "12", "12"])

    def test_deeply_nested_three_level_closure(self):
        code = """
kaam outer(a) {
    rakha x = a
    kaam middle(b) {
        kaam inner(c) {
            badla x = x + b + c
            farka x
        }
        farka inner
    }
    farka middle
}
rakha fn = outer(1)(10)
dekha fn(100)
dekha fn(100)
"""
        self.assertParity(code, ["111", "221"])

    def test_closure_in_for_loop_captures_per_iteration(self):
        code = """
kaam build_fns() {
    rakha fns = []
    ko_lagi i ma [10, 20, 30] {
        jod_suchi(fns, kaam() { farka i })
    }
    farka fns
}
rakha fns = build_fns()
dekha fns[0]()
dekha fns[1]()
dekha fns[2]()
"""
        self.assertParity(code, ["10", "20", "30"])

    def test_local_recursive_function(self):
        code = """
kaam run() {
    kaam fact(n) {
        yadi n <= 1 {
            farka 1
        }
        farka n * fact(n - 1)
    }
    farka fact(5)
}
dekha run()
"""
        self.assertParity(code, ["120"])

    def test_const_upvalue_mutation_fails_compile(self):
        code = """
kaam outer() {
    sthayi x = 10
    farka kaam() {
        badla x = 20
    }
}
"""
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        with self.assertRaises(SikharCompileError):
            Compiler("<test>").compile(ast)

    def test_skc_roundtrip_closure(self):
        code = """
kaam make_counter() {
    rakha n = 0
    farka kaam() {
        badla n = n + 1
        farka n
    }
}
rakha c = make_counter()
dekha c()
dekha c()
"""
        self.assertEqual(run_vm_via_skc(code), ["1", "2"])

    def test_disassembler_shows_closure_opcodes(self):
        code = """
kaam make_counter() {
    rakha n = 0
    farka kaam() {
        badla n = n + 1
        farka n
    }
}
"""
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        chunk = Compiler("<test>").compile(ast)
        dis = Disassembler.disassemble(chunk)
        self.assertIn("OP_CLOSURE", dis)
        self.assertIn("OP_GET_UPVALUE", dis)
        self.assertIn("OP_SET_UPVALUE", dis)
        self.assertIn("local:0", dis)

    def test_global_mutation_visible_across_calls(self):
        code = """
rakha g = 0
kaam bump() {
    badla g = g + 5
}
bump()
bump()
dekha g
"""
        self.assertParity(code, ["10"])


if __name__ == "__main__":
    unittest.main()
