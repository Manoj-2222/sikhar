"""
Tests for upgraded LSP features (Go-to-Definition, Formatting, OOP Symbols),
Type Checker `parent` checks, and VS Code TextMate grammar JSON validity.
"""

import io
import json
import unittest
from pathlib import Path

from sikhar.lexer.lexer import Lexer
from sikhar.lsp.server import SikharLanguageServer
from sikhar.parser.parser import Parser
from sikhar.typecheck import check_program


def lsp_call(server: SikharLanguageServer, req: dict) -> dict | None:
    out_buf = io.BytesIO()
    server.out_stream = out_buf
    server.handle_request(req)
    raw = out_buf.getvalue()
    if not raw:
        return None
    body = raw.split(b"\r\n\r\n", 1)[1]
    return json.loads(body.decode("utf-8"))


class TestToolingUpgrades(unittest.TestCase):
    def test_vscode_grammar_valid_and_includes_new_keywords(self):
        grammar_path = Path(__file__).resolve().parent.parent / "vscode-extension" / "syntaxes" / "sikhar.tmLanguage.json"
        text = grammar_path.read_text(encoding="utf-8")
        data = json.loads(text)
        self.assertEqual(data["scopeName"], "source.sk")
        for kw in ("kaksha", "bastu", "suruwat", "sarne", "gun", "khulla", "gupta", "parent", "sthir", "feri", "niyam", "adhuro", "antya", "mila", "ra", "wa", "hoina", "chaina"):
            self.assertIn(kw, text, f"Missing keyword in VS Code grammar: {kw}")

    def test_lsp_definition_formatting_and_oop_symbols(self):
        code = """kaksha Manche {
    suruwat(naam) {
        badla yo.naam = naam
    }
}
niyam Bolne {
    kaam bol()
}
bastu m = Manche("Ram")
"""
        server = SikharLanguageServer()
        uri = "file:///demo.sk"
        server.documents[uri] = code

        # Capabilities
        init_resp = lsp_call(server, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        caps = init_resp["result"]["capabilities"]
        self.assertTrue(caps["definitionProvider"])
        self.assertTrue(caps["documentFormattingProvider"])

        # Document symbols include Class (5) and Interface (11)
        sym_resp = lsp_call(server, {"jsonrpc": "2.0", "id": 2, "method": "textDocument/documentSymbol", "params": {"textDocument": {"uri": uri}}})
        names = {s["name"]: s["kind"] for s in sym_resp["result"]}
        self.assertEqual(names["Manche"], 5)
        self.assertEqual(names["Bolne"], 11)

        # Go-to-definition from `Manche("Ram")` on line 8 jumps to line 0
        def_resp = lsp_call(server, {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/definition",
            "params": {"textDocument": {"uri": uri}, "position": {"line": 8, "character": 12}},
        })
        self.assertIsNotNone(def_resp["result"])
        self.assertEqual(def_resp["result"]["range"]["start"]["line"], 0)

        # Formatting works on standard Sikhar code
        fmt_uri = "file:///fmt.sk"
        server.documents[fmt_uri] = "rakha x=1+2\ndekha x\n"
        fmt_resp = lsp_call(server, {"jsonrpc": "2.0", "id": 4, "method": "textDocument/formatting", "params": {"textDocument": {"uri": fmt_uri}}})
        self.assertEqual(len(fmt_resp["result"]), 1)
        self.assertIn("rakha x = 1 + 2", fmt_resp["result"][0]["newText"])

    def test_typecheck_parent_outside_subclass(self):
        code = """
kaksha Solo {
    kaam test() {
        farka parent.bol()
    }
}
"""
        tokens = Lexer(code, "<test>").tokenize()
        ast = Parser(tokens, code, "<test>").parse()
        errors = check_program(ast, source=code, filename="<test>")
        self.assertEqual(len(errors), 1)
        self.assertIn("parent", errors[0].message)


if __name__ == "__main__":
    unittest.main()
