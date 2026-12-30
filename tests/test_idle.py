"""
Headless tests for Sikhar Desktop IDLE shell engine & syntax patterns.
"""

import re
import unittest

from sikhar.idle.app import SYNTAX_PATTERNS, SikharShellEngine


class TestSikharIDLE(unittest.TestCase):
    def test_shell_engine_stateful_repl(self):
        out: list[str] = []
        eng = SikharShellEngine(output_fn=out.append)

        ok, _ = eng.eval_line("rakha x = 10")
        self.assertTrue(ok)
        ok, _ = eng.eval_line("dekha x + 5")
        self.assertTrue(ok)
        self.assertEqual(out, ["15"])

        eng.reset()
        ok, err = eng.eval_line("dekha x")
        self.assertFalse(ok)
        self.assertIn("UndefinedVariable", err)

    def test_idle_sample_code_runs_on_vm_and_ast(self):
        from sikhar.idle.app import SAMPLE_CODE
        from sikhar.lexer.lexer import Lexer
        from sikhar.parser.parser import Parser
        from sikhar.interpreter.interpreter import Interpreter
        from sikhar.vm.compiler import Compiler
        from sikhar.vm.vm import VM

        tokens = Lexer(SAMPLE_CODE, "<idle>").tokenize()
        ast = Parser(tokens, SAMPLE_CODE, "<idle>").parse()

        ast_out: list[str] = []
        Interpreter(source=SAMPLE_CODE, filename="<idle>", output_fn=ast_out.append).interpret(ast)
        vm_out: list[str] = []
        chunk = Compiler("<idle>").compile(ast)
        VM(source=SAMPLE_CODE, filename="<idle>", output_fn=vm_out.append).run(chunk)

        self.assertEqual(ast_out, ["Namaste! Mero naam Ram ho."])
        self.assertEqual(vm_out, ["Namaste! Mero naam Ram ho."])

    def test_method_constructor_static_override_and_detached_defaults(self):
        from sikhar.lexer.lexer import Lexer
        from sikhar.parser.parser import Parser
        from sikhar.interpreter.interpreter import Interpreter
        from sikhar.vm.compiler import Compiler
        from sikhar.vm.vm import VM

        code = """
kaksha Base {
    suruwat(naam = "BaseUser") {
        badla yo.naam = naam
    }
    kaam greet(msg = "Namaste", end = "!") {
        farka "{msg}, {yo.naam}{end}"
    }
    sthir kaam tag(prefix = "SK", num = 1) {
        farka "{prefix}-{num}"
    }
}

bastu b1 = Base()
dekha b1.greet()
dekha b1.greet("Hi")
dekha b1.greet("Hello", "...")

rakha fn = b1.greet
dekha fn()
dekha fn("Hey")

dekha Base.tag()
dekha Base.tag("APP")
dekha Base.tag("APP", 9)
"""
        expected = [
            "Namaste, BaseUser!",
            "Hi, BaseUser!",
            "Hello, BaseUser...",
            "Namaste, BaseUser!",
            "Hey, BaseUser!",
            "SK-1",
            "APP-1",
            "APP-9",
        ]
        tokens = Lexer(code, "<idle>").tokenize()
        ast = Parser(tokens, code, "<idle>").parse()

        ast_out: list[str] = []
        Interpreter(source=code, filename="<idle>", output_fn=ast_out.append).interpret(ast)
        vm_out: list[str] = []
        chunk = Compiler("<idle>").compile(ast)
        VM(source=code, filename="<idle>", output_fn=vm_out.append).run(chunk)

        self.assertEqual(ast_out, expected)
        self.assertEqual(vm_out, expected)

    def test_idle_uses_white_light_theme(self):
        from sikhar.idle.app import BG_EDITOR, BG_SHELL
        self.assertEqual(BG_EDITOR.lower(), "#ffffff")
        self.assertEqual(BG_SHELL.lower(), "#ffffff")

    def test_syntax_patterns_compile_and_match_oop_keywords(self):
        sample = 'kaksha Kukur sarne Janawar { suruwat() {} }'
        compiled = [(tag, re.compile(pat)) for tag, pat, _ in SYNTAX_PATTERNS]
        matched_tags = {tag for tag, rx in compiled if rx.search(sample)}
        self.assertIn("oop", matched_tags)


if __name__ == "__main__":
    unittest.main()
