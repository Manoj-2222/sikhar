"""
Comprehensive tests for all 14 Roman Nepali OOP keywords in Sikhar:
  kaksha, bastu, suruwat, sarne, kaam, gun, khulla, gupta,
  yo, parent, sthir, feri, niyam, adhuro
Verifies full AST Interpreter and Bytecode VM parity.
"""

import unittest

from sikhar.errors.error_types import SikharRuntimeError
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


class TestRomanNepaliOOP(unittest.TestCase):
    def assertParity(self, code: str, expected: list[str]) -> None:
        self.assertEqual(run_ast(code), expected, "AST mismatch")
        self.assertEqual(run_vm(code), expected, "VM mismatch")

    def test_kaksha_bastu_suruwat_gun_yo(self):
        code = """
kaksha Bidyarthi {
    khulla gun naam = "Anjaan"
    gun umer = 0

    suruwat(naam, umer) {
        badla yo.naam = naam
        badla yo.umer = umer
    }

    kaam parichay() {
        farka "{yo.naam} ({yo.umer})"
    }
}

bastu s = Bidyarthi("Sita", 19)
dekha s.parichay()
dekha s.naam
"""
        self.assertParity(code, ["Sita (19)", "Sita"])

    def test_sarne_parent_and_feri_override(self):
        code = """
kaksha Janawar {
    gun naam
    suruwat(naam) {
        badla yo.naam = naam
    }
    kaam bol() {
        farka "{yo.naam} le awaj nikalcha"
    }
}

kaksha Kukur sarne Janawar {
    suruwat(naam) {
        parent.suruwat(naam)
    }
    feri kaam bol() {
        farka "{parent.bol()} - Bhau!"
    }
}

bastu k = Kukur("Tommy")
dekha k.bol()
"""
        self.assertParity(code, ["Tommy le awaj nikalcha - Bhau!"])

    def test_feri_without_parent_method_fails(self):
        code = """
kaksha Base {}
kaksha Child sarne Base {
    feri kaam nope() {
        farka 1
    }
}
"""
        with self.assertRaises(SikharRuntimeError):
            run_ast(code)
        with self.assertRaises(SikharRuntimeError):
            run_vm(code)

    def test_gupta_private_enforced(self):
        code = """
kaksha BankKhata {
    gupta gun rakam = 0
    suruwat(rakam) {
        badla yo.rakam = rakam
    }
    khulla kaam hera() {
        farka yo.rakam
    }
}

bastu k = BankKhata(500)
dekha k.hera()
"""
        self.assertParity(code, ["500"])

        bad = code + "\ndekha k.rakam\n"
        with self.assertRaises(SikharRuntimeError):
            run_ast(bad)
        with self.assertRaises(SikharRuntimeError):
            run_vm(bad)

    def test_sthir_static_property_and_method(self):
        code = """
kaksha Ganit {
    sthir gun PI = 3.14
    sthir kaam square(x) {
        farka x * x
    }
}
dekha Ganit.PI
dekha Ganit.square(6)
"""
        self.assertParity(code, ["3.14", "36"])

    def test_niyam_interface_contract(self):
        ok_code = """
niyam Bolne {
    kaam bol()
}
kaksha Manche niyam Bolne {
    kaam bol() {
        farka "Namaste!"
    }
}
bastu m = Manche()
dekha m.bol()
"""
        self.assertParity(ok_code, ["Namaste!"])

        bad_code = """
niyam Bolne {
    kaam bol()
}
kaksha Silent niyam Bolne {}
"""
        with self.assertRaises(SikharRuntimeError):
            run_ast(bad_code)
        with self.assertRaises(SikharRuntimeError):
            run_vm(bad_code)

    def test_adhuro_abstract_class_and_method(self):
        cannot_init = """
adhuro kaksha Aakar {
    adhuro kaam area()
}
bastu a = Aakar()
"""
        with self.assertRaises(SikharRuntimeError):
            run_ast(cannot_init)
        with self.assertRaises(SikharRuntimeError):
            run_vm(cannot_init)

        concrete = """
adhuro kaksha Aakar {
    adhuro kaam area()
}
kaksha Barga sarne Aakar {
    suruwat(l) {
        badla yo.l = l
    }
    kaam area() {
        farka yo.l * yo.l
    }
}
bastu b = Barga(5)
dekha b.area()
"""
        self.assertParity(concrete, ["25"])


if __name__ == "__main__":
    unittest.main()
