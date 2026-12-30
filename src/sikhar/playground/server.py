"""
Sikhar Playground HTTP Server.
Serves the self-contained browser UI and exposes:
  - POST /api/wasm : compiles .sk source -> raw WebAssembly (.wasm) binary
  - POST /api/run  : runs .sk source on VM or AST interpreter with type check + disassembly
"""

import json
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict

from ..errors.error_types import SikharError
from ..interpreter.interpreter import Interpreter
from ..lexer.lexer import Lexer
from ..parser.parser import Parser
from ..typecheck import check_program
from ..vm.compiler import Compiler
from ..vm.disassembler import Disassembler
from ..vm.vm import VM
from ..wasm import compile_source_to_wasm

HTML_PATH = Path(__file__).resolve().parent / "index.html"


def compile_wasm_payload(source: str) -> bytes:
    return compile_source_to_wasm(source, filename="playground.sk")


def run_sikhar_payload(source: str, engine: str = "vm") -> Dict[str, Any]:
    outputs: list[str] = []
    errors: list[str] = []
    disassembly = ""

    t0 = time.perf_counter()
    try:
        tokens = Lexer(source, "playground.sk").tokenize()
        ast = Parser(tokens, source, "playground.sk").parse()

        type_errors = check_program(ast, source=source, filename="playground.sk")
        if type_errors:
            errors = [f"[Line {e.line}] TypeError: {e.message}" for e in type_errors]
            return {
                "ok": False,
                "output": "",
                "errors": errors,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "disassembly": "",
            }

        if engine == "ast":
            Interpreter(source=source, filename="playground.sk", output_fn=outputs.append).interpret(ast)
        else:
            chunk = Compiler("playground.sk").compile(ast)
            disassembly = Disassembler.disassemble(chunk, "playground.sk")
            VM(source=source, filename="playground.sk", output_fn=outputs.append).run(chunk)

        return {
            "ok": True,
            "output": "\n".join(outputs),
            "errors": [],
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "disassembly": disassembly,
        }
    except SikharError as err:
        return {
            "ok": False,
            "output": "\n".join(outputs),
            "errors": [f"[Line {err.line}] {err.error_type_name}: {err.message}"],
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "disassembly": disassembly,
        }
    except Exception as exc:
        return {
            "ok": False,
            "output": "\n".join(outputs),
            "errors": [str(exc)],
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "disassembly": disassembly,
        }


class PlaygroundHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep terminal output clean

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html = HTML_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/api/examples":
            examples_dir = Path.cwd() / "examples"
            if not examples_dir.exists():
                examples_dir = Path(__file__).resolve().parent.parent.parent.parent / "examples"
            items = []
            if examples_dir.exists():
                for sk_file in sorted(examples_dir.glob("*.sk")):
                    try:
                        items.append({
                            "name": sk_file.name,
                            "code": sk_file.read_text(encoding="utf-8"),
                        })
                    except Exception:
                        pass
            self._send_json(200, {"ok": True, "examples": items})
        else:
            self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        try:
            data = self._read_json()
        except Exception:
            self._send_json(400, {"ok": False, "errors": ["Invalid JSON payload"]})
            return

        source = str(data.get("code", ""))

        if self.path == "/api/wasm":
            t0 = time.perf_counter()
            try:
                wasm_bytes = compile_wasm_payload(source)
                compile_ms = round((time.perf_counter() - t0) * 1000, 2)
                self.send_response(200)
                self.send_header("Content-Type", "application/wasm")
                self.send_header("Content-Length", str(len(wasm_bytes)))
                self.send_header("X-Compile-Ms", str(compile_ms))
                self.send_header("X-Wasm-Bytes", str(len(wasm_bytes)))
                self.end_headers()
                self.wfile.write(wasm_bytes)
            except SikharError as err:
                self._send_json(
                    400,
                    {"ok": False, "errors": [f"[Line {err.line}] {err.error_type_name}: {err.message}"]},
                )
            except Exception as exc:
                self._send_json(500, {"ok": False, "errors": [str(exc)]})
            return

        if self.path == "/api/run":
            engine = str(data.get("engine", "vm"))
            result = run_sikhar_payload(source, engine=engine)
            self._send_json(200, result)
            return

        if self.path == "/api/format":
            try:
                from ..formatter.formatter import Formatter
                formatted = Formatter().format_code(source, "playground.sk")
                self._send_json(200, {"ok": True, "code": formatted})
            except SikharError as err:
                self._send_json(
                    400,
                    {"ok": False, "errors": [f"[Line {err.line}] {err.error_type_name}: {err.message}"]},
                )
            return

        self.send_error(404, "Not Found")


def start_playground(host: str = "127.0.0.1", port: int = 8080, open_browser: bool = True) -> int:
    server: HTTPServer | None = None
    chosen_port = port

    # Try requested port first, then automatically fall back to the next free port
    for candidate in [*range(port, port + 20), 0]:
        try:
            server = HTTPServer((host, candidate), PlaygroundHandler)
            chosen_port = server.server_address[1]
            break
        except OSError:
            continue

    if server is None:
        print(f"Error: Could not bind Sikhar Playground to any local port starting at {port}.")
        return 1

    if chosen_port != port:
        print(f"Port {port} is busy — automatically switched to port {chosen_port}.")

    url = f"http://{host}:{chosen_port}"
    print(f"Sikhar Playground running at {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPlayground stopped.")
    finally:
        server.server_close()
    return 0
