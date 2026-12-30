"""
Tests for Nepali OOP: `varg` (class), `nirmaan` (constructor), and `yo` (self/this).
Verifies full AST Interpreter and Bytecode VM parity.
"""

import unittest

from sikhar.errors.error_types import SikharCompileError, SikharTypeError
from sikhar.interpreter.interpreter import Interpreter
from sikhar.lexer.lexer import Lexer
from sikhar.parser.parser import Parser
from sikhar.typecheck import check_program
from sikhar.vm.compiler import Compiler
from sikhar.vm.disassembler import Disassembler
from sikhar.vm.serializer import deserialize_chunk, serialize_chunk
from sikhar.vm.vm import VM


def run_ast(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    Interpreter(source=code, filename="<test>", output_fn=outputs.append).interpret(ast)
    return outputs


def run_vm(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    chunk = Compiler("<test>").compile(ast)
    VM(source=code, filename="<test>", output_fn=outputs.append).run(chunk)
    return outputs


def run_vm_via_skc(code: str) -> list[str]:
    outputs: list[str] = []
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    chunk = Compiler("<test>").compile(ast)
    loaded = deserialize_chunk(serialize_chunk(chunk), "<test.skc>")
    VM(source=code, filename="<test.skc>", output_fn=outputs.append).run(loaded)
    return outputs


class TestNepaliClasses(unittest.TestCase):
    def assertParity(self, code: str, expected: list[str]) -> None:
        ast_out = run_ast(code)
        vm_out = run_vm(code)
        self.assertEqual(ast_out, expected, "AST interpreter mismatch")
        self.assertEqual(vm_out, expected, "Bytecode VM mismatch")
        self.assertEqual(ast_out, vm_out, "AST vs VM parity mismatch")

    def test_basic_varg_nirmaan_yo(self):
        code = """
varg Manche {
    nirmaan(naam, umer) {
        badla yo.naam = naam
        badla yo.umer = umer
    }

    kaam parichay() {
        farka "Mero naam {yo.naam} ho, umer {yo.umer}."
    }

    kaam badha_umer() {
        badla yo.umer = yo.umer + 1
    }
}

rakha ram = Manche("Ram", 25)
dekha ram.parichay()
ram.badha_umer()
dekha ram.umer
"""
        self.assertParity(code, ["Mero naam Ram ho, umer 25.", "26"])

    def test_multiple_independent_instances(self):
        code = """
varg Counter {
    nirmaan(start) {
        badla yo.val = start
    }
    kaam inc() {
        badla yo.val = yo.val + 1
        farka yo.val
    }
}
rakha a = Counter(0)
rakha b = Counter(10)
dekha a.inc()
dekha b.inc()
dekha a.inc()
"""
        self.assertParity(code, ["1", "11", "2"])

    def test_bound_method_detached(self):
        code = """
varg Greeter {
    nirmaan(naam) {
        badla yo.naam = naam
    }
    kaam bol(msg) {
        farka "{msg}, {yo.naam}!"
    }
}
rakha g = Greeter("Sita")
rakha fn = g.bol
dekha fn("Namaste")
"""
        self.assertParity(code, ["Namaste, Sita!"])

    def test_closure_inside_method_captures_yo(self):
        code = """
varg Box {
    nirmaan(v) {
        badla yo.v = v
    }
    kaam getter() {
        farka kaam() {
            farka yo.v
        }
    }
}
rakha b = Box(99)
rakha get_v = b.getter()
dekha get_v()
badla b.v = 123
dekha get_v()
"""
        self.assertParity(code, ["99", "123"])

    def test_varg_without_constructor(self):
        code = """
varg Simple {
    kaam namaste() {
        farka "Namaste!"
    }
}
rakha s = Simple()
dekha s.namaste()
"""
        self.assertParity(code, ["Namaste!"])

    def test_local_varg_inside_function(self):
        code = """
kaam demo() {
    varg Point {
        nirmaan(x, y) {
            badla yo.x = x
            badla yo.y = y
        }
        kaam sum() {
            farka yo.x + yo.y
        }
    }
    rakha p = Point(3, 4)
    farka p.sum()
}
dekha demo()
"""
        self.assertParity(code, ["7"])

    def test_skc_roundtrip_and_disassembler(self):
        code = """
varg Point {
    nirmaan(x, y) {
        badla yo.x = x
        badla yo.y = y
    }
    kaam sum() {
        farka yo.x + yo.y
    }
}
rakha p = Point(7, 8)
dekha p.sum()
"""
        self.assertEqual(run_vm_via_skc(code), ["15"])
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        chunk = Compiler("<test>").compile(ast)
        dis = Disassembler.disassemble(chunk)
        self.assertIn("OP_CLASS", dis)
        self.assertIn("OP_CONSTRUCTOR", dis)
        self.assertIn("OP_METHOD", dis)

    def test_yo_outside_class_errors(self):
        code = "dekha yo"
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        with self.assertRaises(SikharCompileError):
            Compiler("<test>").compile(ast)
        type_errors = check_program(ast, source=code, filename="<test>")
        self.assertEqual(len(type_errors), 1)
        self.assertIn("yo", type_errors[0].message)

    def test_typecheck_constructor_arity(self):
        code = """
varg Manche {
    nirmaan(naam, umer) {
        badla yo.naam = naam
        badla yo.umer = umer
    }
}
rakha m = Manche("Ram")
"""
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        type_errors = check_program(ast, source=code, filename="<test>")
        self.assertEqual(len(type_errors), 1)
        self.assertIn("expects 2 arguments, got 1", type_errors[0].message)


if __name__ == "__main__":
    unittest.main()
