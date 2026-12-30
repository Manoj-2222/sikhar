"""
Tests for Nepali `antya` (finally) and `mila` (match) with AST + VM parity.
"""

import unittest

from sikhar.errors.error_types import SikharUserThrowError
from sikhar.interpreter.interpreter import Interpreter
from sikhar.lexer.lexer import Lexer
from sikhar.parser.parser import Parser
from sikhar.vm.compiler import Compiler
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


class TestAntyaAndMila(unittest.TestCase):
    def assertParity(self, code: str, expected: list[str]) -> None:
        ast_out = run_ast(code)
        vm_out = run_vm(code)
        self.assertEqual(ast_out, expected, "AST interpreter mismatch")
        self.assertEqual(vm_out, expected, "Bytecode VM mismatch")

    def test_try_catch_finally_normal_path(self):
        code = """
koshish {
    dekha "try"
} samata e {
    dekha "catch"
} antya {
    dekha "finally"
}
"""
        self.assertParity(code, ["try", "finally"])

    def test_try_catch_finally_caught_error(self):
        code = """
koshish {
    dekha "try"
    fal "boom"
    dekha "never"
} samata e {
    dekha "catch:{e}"
} antya {
    dekha "finally"
}
"""
        self.assertParity(code, ["try", "catch:boom", "finally"])

    def test_try_finally_without_catch_normal(self):
        code = """
koshish {
    dekha "work"
} antya {
    dekha "cleanup"
}
"""
        self.assertParity(code, ["work", "cleanup"])

    def test_try_finally_without_catch_rethrows(self):
        code = """
koshish {
    dekha "work"
    fal "err"
} antya {
    dekha "cleanup"
}
"""
        ast_out: list[str] = []
        vm_out: list[str] = []

        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        with self.assertRaises(SikharUserThrowError):
            Interpreter(source=code, filename="<test>", output_fn=ast_out.append).interpret(ast)
        self.assertEqual(ast_out, ["work", "cleanup"])

        chunk = Compiler("<test>").compile(ast)
        with self.assertRaises(SikharUserThrowError):
            VM(source=code, filename="<test>", output_fn=vm_out.append).run(chunk)
        self.assertEqual(vm_out, ["work", "cleanup"])

    def test_mila_number_string_and_wildcard(self):
        code = """
kaam day_name(d) {
    mila d {
        1 => farka "Aitabaar"
        2 => {
            farka "Sombaar"
        }
        "sat" => farka "Sanibaar"
        _ => farka "Arko din"
    }
}
dekha day_name(1)
dekha day_name(2)
dekha day_name("sat")
dekha day_name(99)
"""
        self.assertParity(code, ["Aitabaar", "Sombaar", "Sanibaar", "Arko din"])

    def test_mila_natra_default_and_top_level(self):
        code = """
rakha rang = "hario"
mila rang {
    "rato" => dekha "Rato"
    natra => dekha "Arko rang"
}
"""
        self.assertParity(code, ["Arko rang"])

    def test_mila_evaluates_subject_once(self):
        code = """
rakha calls = 0
kaam get_val() {
    badla calls = calls + 1
    farka 3
}
mila get_val() {
    1 => dekha "one"
    2 => dekha "two"
    3 => dekha "three"
    _ => dekha "other"
}
dekha calls
"""
        self.assertParity(code, ["three", "1"])


if __name__ == "__main__":
    unittest.main()
