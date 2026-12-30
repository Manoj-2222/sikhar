"""
Tests for Sikhar Gradual Static Type Checker, CLI `sk check`, and LSP integration.
"""

import unittest

from sikhar.lexer.lexer import Lexer
from sikhar.lsp.server import SikharLanguageServer
from sikhar.parser.parser import Parser
from sikhar.typecheck import check_program


def typecheck(code: str):
    tokens = Lexer(code, "<test>").tokenize()
    ast = Parser(tokens, code, "<test>").parse()
    return check_program(ast, source=code, filename="<test>")


class TestTypeChecker(unittest.TestCase):
    def test_valid_annotations_pass(self):
        code = """
rakha a: number = 10
rakha b: decimal = 3.14
rakha c: decimal = 5
rakha s: text = "namaste"
rakha ok: boolean = sacho
rakha items: list = [1, 2, 3]
rakha m: map = {"k": "v"}
rakha n: null = khali
rakha f: kaam = kaam(x) { farka x }
sthayi PI: decimal = 3.14159
"""
        self.assertEqual(typecheck(code), [])

    def test_untyped_code_stays_dynamic(self):
        code = """
rakha x = 10
badla x = "now a string"
badla x = [1, 2]
"""
        self.assertEqual(typecheck(code), [])

    def test_var_decl_type_mismatch(self):
        code = 'rakha x: number = "hello"'
        errors = typecheck(code)
        self.assertEqual(len(errors), 1)
        self.assertIn("cannot assign 'text'", errors[0].message)
        self.assertIn("'number'", errors[0].message)

    def test_const_decl_type_mismatch(self):
        code = 'sthayi MAX: number = sacho'
        errors = typecheck(code)
        self.assertEqual(len(errors), 1)
        self.assertIn("cannot assign 'boolean'", errors[0].message)

    def test_unknown_type_annotation(self):
        code = "rakha x: banana = 1"
        errors = typecheck(code)
        self.assertEqual(len(errors), 1)
        self.assertIn("Unknown type annotation 'banana'", errors[0].message)

    def test_reassignment_violates_declared_type(self):
        code = """
rakha x: number = 10
badla x = "oops"
"""
        errors = typecheck(code)
        self.assertEqual(len(errors), 1)
        self.assertIn("cannot assign 'text'", errors[0].message)

    def test_const_mutation_caught_statically(self):
        code = """
sthayi LIMIT = 100
badla LIMIT = 200
"""
        errors = typecheck(code)
        self.assertEqual(len(errors), 1)
        self.assertIn("Cannot modify constant 'LIMIT'", errors[0].message)

    def test_invalid_binary_and_unary_operators(self):
        code = """
rakha a = "hi" - 1
rakha b = -"hi"
rakha c = "a" < 10
"""
        errors = typecheck(code)
        self.assertEqual(len(errors), 3)

    def test_calling_non_callable_and_arity_mismatch(self):
        code = """
rakha x: number = 42
x()
kaam add(a, b) {
    farka a + b
}
add(1)
"""
        errors = typecheck(code)
        self.assertEqual(len(errors), 2)
        self.assertIn("not callable", errors[0].message)
        self.assertIn("expects 2 arguments, got 1", errors[1].message)

    def test_lsp_reports_type_diagnostics(self):
        server = SikharLanguageServer()
        diags = server.compute_diagnostics("file:///test.sk", 'rakha age: number = "twenty"')
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0]["source"], "sikhar-typecheck")
        self.assertIn("cannot assign 'text'", diags[0]["message"])

    def test_nested_scope_shadowing(self):
        code = """
rakha x: number = 1
yadi sacho {
    rakha x: text = "inner"
    badla x = "still text"
}
badla x = 2
"""
        self.assertEqual(typecheck(code), [])

    def test_nepali_type_annotations_and_logical_keywords(self):
        code = """
rakha umer: sankhya = 20
rakha mulya: dashamlav = 99.5
rakha naam: paath = "Sita"
rakha sakriya: satya = sacho
rakha saman: suchi = [1, 2]
rakha jankari: naksa = {"a": 1}
rakha kehi: sabai = khali
yadi sakriya ra hoina jutho wa chaina jutho {
    dekha naam
}
"""
        self.assertEqual(typecheck(code), [])

        bad = 'rakha umer: sankhya = "twenty"'
        errors = typecheck(bad)
        self.assertEqual(len(errors), 1)
        self.assertIn("cannot assign 'text'", errors[0].message)
        self.assertIn("'number'", errors[0].message)


if __name__ == "__main__":
    unittest.main()
