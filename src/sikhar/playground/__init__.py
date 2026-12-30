"""
Sikhar Interactive Browser Playground
Zero-dependency HTTP server that compiles .sk code to live WebAssembly (.wasm)
for execution right inside the browser, or runs full Sikhar programs on the VM/AST.
"""

from .server import start_playground

__all__ = ["start_playground"]
