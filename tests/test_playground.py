"""
Tests for Sikhar Interactive Browser Playground server & payloads.
"""

import json
import threading
import unittest
from http.server import HTTPServer
from urllib.request import Request, urlopen

from sikhar.playground.server import PlaygroundHandler, run_sikhar_payload
from sikhar.wasm.encoder import WASM_MAGIC, WASM_VERSION


class TestPlayground(unittest.TestCase):
    def test_run_payload_vm_and_ast(self):
        code = 'rakha x = 10\ndekha x + 5'
        vm_res = run_sikhar_payload(code, engine="vm")
        self.assertTrue(vm_res["ok"])
        self.assertEqual(vm_res["output"], "15")
        self.assertIn("OP_ADD", vm_res["disassembly"])

        ast_res = run_sikhar_payload(code, engine="ast")
        self.assertTrue(ast_res["ok"])
        self.assertEqual(ast_res["output"], "15")

    def test_run_payload_catches_type_error(self):
        res = run_sikhar_payload('rakha n: sankhya = "nope"', engine="vm")
        self.assertFalse(res["ok"])
        self.assertTrue(any("TypeError" in e for e in res["errors"]))

    def test_http_endpoints(self):
        server = HTTPServer(("127.0.0.1", 0), PlaygroundHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # GET /
            with urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("Sikhar", html)
                self.assertIn("WebAssembly.instantiate", html)

            # POST /api/wasm
            req = Request(
                f"http://127.0.0.1:{port}/api/wasm",
                data=json.dumps({"code": "kaam sq(x) { farka x * x }"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("Content-Type"), "application/wasm")
                wasm_bytes = resp.read()
                self.assertTrue(wasm_bytes.startswith(WASM_MAGIC + WASM_VERSION))

            # GET /api/examples
            with urlopen(f"http://127.0.0.1:{port}/api/examples") as resp:
                self.assertEqual(resp.status, 200)
                ex_data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(ex_data["ok"])
                self.assertIsInstance(ex_data["examples"], list)

            # POST /api/format
            req_fmt = Request(
                f"http://127.0.0.1:{port}/api/format",
                data=json.dumps({"code": "rakha x=1+2\ndekha x\n"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req_fmt) as resp:
                self.assertEqual(resp.status, 200)
                fmt_data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(fmt_data["ok"])
                self.assertIn("rakha x = 1 + 2", fmt_data["code"])

            # POST /api/run
            req2 = Request(
                f"http://127.0.0.1:{port}/api/run",
                data=json.dumps({"code": 'dekha "Namaste"', "engine": "vm"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req2) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["output"], "Namaste")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
