"""
Tests for Sikhar Direct WebAssembly (.wasm) Binary Emitter.
Executes generated .wasm binaries live in Node.js WebAssembly runtime when available.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sikhar.errors.error_types import SikharCompileError
from sikhar.wasm import compile_file_to_wasm, compile_source_to_wasm
from sikhar.wasm.encoder import WASM_MAGIC, WASM_VERSION, encode_sleb128, encode_uleb128

HAS_NODE = shutil.which("node") is not None


def run_wasm_in_node(wasm_bytes: bytes, call_expr: str) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        wasm_path = Path(tmpdir) / "out.wasm"
        wasm_path.write_bytes(wasm_bytes)
        js = f"""
const fs = require('fs');
const bytes = fs.readFileSync({json.dumps(str(wasm_path))});
const prints = [];
let mem = null;
const decoder = new TextDecoder('utf-8');
WebAssembly.instantiate(bytes, {{
    env: {{
        dekha: (x) => prints.push(x),
        dekha_str: (ptr, len) => {{
            const view = new Uint8Array(mem.buffer, ptr, len);
            prints.push(decoder.decode(view));
        }},
    }},
}}).then((res) => {{
    mem = res.instance.exports.memory;
    const value = {call_expr};
    console.log(JSON.stringify({{ value, prints }}));
}}).catch((err) => {{
    console.error(err);
    process.exit(1);
}});
"""
        proc = subprocess.run(["node", "-e", js], capture_output=True, text=True)
        if proc.returncode != 0:
            raise AssertionError(f"Node.js WASM execution failed:\n{proc.stderr}")
        return json.loads(proc.stdout.strip())


class TestWasmEmitter(unittest.TestCase):
    def test_leb128_encoders(self):
        self.assertEqual(encode_uleb128(0), b"\x00")
        self.assertEqual(encode_uleb128(624485), b"\xe5\x8e\x26")
        self.assertEqual(encode_sleb128(0), b"\x00")
        self.assertEqual(encode_sleb128(-123456), b"\xc0\xbb\x78")

    def test_wasm_header(self):
        wasm = compile_source_to_wasm("dekha 42")
        self.assertTrue(wasm.startswith(WASM_MAGIC + WASM_VERSION))

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_arithmetic_and_function_export(self):
        code = """
kaam add(a, b) {
    farka a + b
}
kaam calc(x) {
    farka (x * 2 + 10) / 4 - 1
}
"""
        wasm = compile_source_to_wasm(code)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.add(5, 7)")["value"], 12)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.calc(7)")["value"], 5)

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_recursive_fibonacci(self):
        code = """
kaam fib(n) {
    yadi n <= 1 {
        farka n
    }
    farka fib(n - 1) + fib(n - 2)
}
"""
        wasm = compile_source_to_wasm(code)
        res = run_wasm_in_node(wasm, "res.instance.exports.fib(10)")
        self.assertEqual(res["value"], 55)

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_while_loop_factorial_and_break_continue(self):
        code = """
kaam fact(n) {
    rakha result = 1
    rakha i = 2
    jaba i <= n {
        badla result = result * i
        badla i = i + 1
    }
    farka result
}

kaam sum_odds_until_7() {
    rakha s = 0
    rakha i = 0
    jaba i < 20 {
        badla i = i + 1
        yadi i == 8 {
            rok
        }
        yadi i % 2 == 0 {
            jaari
        }
        badla s = s + i
    }
    farka s
}
"""
        wasm = compile_source_to_wasm(code)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.fact(6)")["value"], 720)
        # 1 + 3 + 5 + 7 = 16
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.sum_odds_until_7()")["value"], 16)

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_if_elif_else_and_nepali_logical_ops(self):
        code = """
kaam classify(x) {
    yadi x > 0 ra x < 10 {
        farka 1
    } athawa x == 0 wa hoina (x > 0) {
        farka 2
    } natra {
        farka 3
    }
}
"""
        wasm = compile_source_to_wasm(code)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.classify(5)")["value"], 1)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.classify(-3)")["value"], 2)
        self.assertEqual(run_wasm_in_node(wasm, "res.instance.exports.classify(50)")["value"], 3)

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_dekha_host_import_and_main(self):
        code = """
rakha x = 10
rakha y = 25
dekha x + y
dekha x * 2
"""
        wasm = compile_source_to_wasm(code)
        res = run_wasm_in_node(wasm, "res.instance.exports.main()")
        self.assertEqual(res["prints"], [35, 20])

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_strings_in_linear_memory(self):
        code = '''
rakha msg = "Namaste Sikhar!"
dekha msg
dekha "नमस्ते"
'''
        wasm = compile_source_to_wasm(code)
        res = run_wasm_in_node(wasm, "res.instance.exports.main()")
        self.assertEqual(res["prints"], ["Namaste Sikhar!", "नमस्ते"])

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_lists_indexing_mutation_and_lamba(self):
        code = """
kaam demo() {
    rakha arr = [10, 20, 30]
    dekha lamba(arr)
    dekha arr[1]
    badla arr[1] = 99
    farka arr[0] + arr[1] + arr[2]
}
"""
        wasm = compile_source_to_wasm(code)
        res = run_wasm_in_node(wasm, "res.instance.exports.demo()")
        self.assertEqual(res["prints"], [3, 20])
        self.assertEqual(res["value"], 139)

    @unittest.skipUnless(HAS_NODE, "Node.js not available for live WASM execution")
    def test_ko_lagi_loop_over_list_with_break_continue(self):
        code = """
kaam sum_list() {
    rakha nums = [5, 10, 15, 20, 100]
    rakha total = 0
    ko_lagi x ma nums {
        yadi x == 10 {
            jaari
        }
        yadi x == 100 {
            rok
        }
        badla total = total + x
    }
    farka total
}
"""
        wasm = compile_source_to_wasm(code)
        res = run_wasm_in_node(wasm, "res.instance.exports.sum_list()")
        # 5 + 15 + 20 = 40
        self.assertEqual(res["value"], 40)

    def test_unsupported_feature_raises_clean_error(self):
        with self.assertRaises(SikharCompileError):
            compile_source_to_wasm('rakha m = {"a": 1}')

    def test_compile_file_to_wasm(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "demo.sk"
            src.write_text("kaam double(x) { farka x * 2 }\n", encoding="utf-8")
            out = Path(compile_file_to_wasm(str(src)))
            self.assertTrue(out.exists())
            self.assertTrue(out.read_bytes().startswith(WASM_MAGIC + WASM_VERSION))


if __name__ == "__main__":
    unittest.main()
