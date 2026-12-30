"""
Tests for list/string slicing (`arr[a:b]`, `arr[:b]`, `arr[a:]`, `arr[::-1]`)
and default function parameters (`kaam greet(naam, msg = "Namaste")`).
Verifies full AST Interpreter and Bytecode VM parity.
"""

import unittest

from sikhar.errors.error_types import SikharSyntaxError, SikharTypeError
from sikhar.interpreter.interpreter import Interpreter
from sikhar.lexer.lexer import Lexer
from sikhar.parser.parser import Parser
from sikhar.vm.compiler import Compiler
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


class TestSlicingAndDefaults(unittest.TestCase):
    def assertParity(self, code: str, expected: list[str]) -> None:
        self.assertEqual(run_ast(code), expected, "AST mismatch")
        self.assertEqual(run_vm(code), expected, "VM mismatch")

    def test_list_slicing(self):
        code = """
rakha nums = [10, 20, 30, 40, 50]
dekha nums[1:4]
dekha nums[:2]
dekha nums[3:]
dekha nums[::2]
dekha nums[::-1]
"""
        self.assertParity(
            code,
            [
                "[20, 30, 40]",
                "[10, 20]",
                "[40, 50]",
                "[10, 30, 50]",
                "[50, 40, 30, 20, 10]",
            ],
        )

    def test_string_slicing(self):
        code = """
rakha s = "Sikhar"
dekha s[0:3]
dekha s[3:]
dekha s[:2]
dekha s[::-1]
"""
        self.assertParity(code, ["Sik", "har", "Si", "rahkiS"])

    def test_default_parameters_and_override(self):
        code = """
kaam greet(naam, msg = "Namaste", end = "!") {
    farka "{msg}, {naam}{end}"
}
dekha greet("Ram")
dekha greet("Sita", "Hello")
dekha greet("Hari", "Welcome", "...")
"""
        self.assertParity(code, ["Namaste, Ram!", "Hello, Sita!", "Welcome, Hari..."])

    def test_too_few_args_raises_type_error(self):
        code = """
kaam greet(naam, msg = "Namaste") {
    farka "{msg}, {naam}"
}
greet()
"""
        with self.assertRaises(SikharTypeError):
            run_ast(code)
        with self.assertRaises(SikharTypeError):
            run_vm(code)

    def test_non_default_after_default_syntax_error(self):
        code = 'kaam bad(a = 1, b) { farka a + b }'
        with self.assertRaises(SikharSyntaxError):
            tokens = Lexer(code, "<test>").tokenize()
            Parser(tokens, code, "<test>").parse()

    def test_defaults_skc_roundtrip(self):
        code = """
kaam add(a, b = 10) {
    farka a + b
}
dekha add(5)
dekha add(5, 2)
"""
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        chunk = Compiler("<test>").compile(ast)
        loaded = deserialize_chunk(serialize_chunk(chunk), "<test.skc>")
        out: list[str] = []
        VM(filename="<test.skc>", output_fn=out.append).run(loaded)
        self.assertEqual(out, ["15", "7"])


if __name__ == "__main__":
    unittest.main()
