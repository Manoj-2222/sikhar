"""
Sikhar Direct WebAssembly (.wasm) Emitter
Zero external dependencies (no gcc/clang/rustc required).
Compiles numeric, control-flow, and recursive Sikhar (.sk) programs directly
into W3C WebAssembly binary format (.wasm).
"""

from .compiler import WasmCompiler, compile_file_to_wasm, compile_source_to_wasm

__all__ = [
    "WasmCompiler",
    "compile_file_to_wasm",
    "compile_source_to_wasm",
]
