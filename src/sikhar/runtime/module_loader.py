"""
Sikhar Module Loader
Loads local .sk files and standard library packages with caching and scope isolation.
"""

from pathlib import Path
from typing import Any, Dict, Optional

from ..interpreter.values import SikharModule
from ..std import get_std_module
from ..errors.error_types import SikharRuntimeError


class ModuleLoader:
    def __init__(self):
        self.cache: Dict[str, SikharModule] = {}

    def _resolve_package_path(self, module_name: str, start_dir: Path) -> Optional[Path]:
        """Search upward for an installed package in `.sikhar/packages/<module_name>/`."""
        search_dirs = [start_dir, *start_dir.parents]
        cwd = Path.cwd().resolve()
        if cwd not in search_dirs:
            search_dirs.append(cwd)

        for directory in search_dirs:
            pkg_dir = directory / ".sikhar" / "packages" / module_name
            if not pkg_dir.exists() or not pkg_dir.is_dir():
                continue

            # Prefer manifest `main` entry if present
            manifest = pkg_dir / "sikhar.toml"
            if manifest.exists():
                from ..pkg.manager import load_manifest
                data = load_manifest(manifest)
                main_entry = data.get("main")
                if main_entry and (pkg_dir / main_entry).exists():
                    return pkg_dir / main_entry

            for candidate in (
                pkg_dir / f"{module_name}.sk",
                pkg_dir / "src" / "main.sk",
                pkg_dir / "main.sk",
            ):
                if candidate.exists():
                    return candidate
        return None

    def load_module(
        self,
        module_path: str,
        current_file: str = "<stdin>",
        line: int = 1,
        column: int = 1,
    ) -> SikharModule:
        # Check if standard library module
        std_mod = get_std_module(module_path)
        if std_mod is not None:
            return std_mod

        # Resolve local file path
        if current_file and current_file not in ("<stdin>", "<repl>"):
            base_dir = Path(current_file).resolve().parent
        else:
            base_dir = Path.cwd().resolve()

        target_path = base_dir / module_path
        # If no extension specified, try appending .sk
        if not target_path.exists() and not module_path.endswith(".sk"):
            target_path = base_dir / f"{module_path}.sk"

        # If not found locally, check installed packages in .sikhar/packages/
        pkg_mod_name: Optional[str] = None
        if not target_path.exists() and "/" not in module_path and "\\" not in module_path:
            candidate_pkg = module_path.removesuffix(".sk")
            pkg_entry = self._resolve_package_path(candidate_pkg, base_dir)
            if pkg_entry is not None:
                target_path = pkg_entry
                pkg_mod_name = candidate_pkg

        canonical_path = str(target_path.resolve())

        if canonical_path in self.cache:
            return self.cache[canonical_path]

        if not target_path.exists():
            raise SikharRuntimeError(
                f"Cannot find module '{module_path}' (resolved to '{canonical_path}')",
                filename=current_file,
                line=line,
                column=column,
            )

        try:
            source = target_path.read_text(encoding="utf-8")
        except Exception as e:
            raise SikharRuntimeError(
                f"Error reading module file '{canonical_path}': {e}",
                filename=current_file,
                line=line,
                column=column,
            )

        from ..lexer.lexer import Lexer
        from ..parser.parser import Parser
        from ..interpreter.interpreter import Interpreter

        tokens = Lexer(source, canonical_path).tokenize()
        ast = Parser(tokens, source, canonical_path).parse()

        # Create isolated interpreter for module
        module_interp = Interpreter(source=source, filename=canonical_path)
        # Register module in cache before execution to prevent infinite recursion on circular imports
        mod_name = pkg_mod_name if pkg_mod_name is not None else target_path.stem
        module_obj = SikharModule(mod_name, {})
        self.cache[canonical_path] = module_obj

        # Track exported symbols
        exported_symbols = set()
        from ..parser.ast_nodes import (
            ExportStatement,
            VariableDeclaration,
            ConstantDeclaration,
            FunctionDeclaration,
            ClassDeclaration,
        )

        for stmt in ast.statements:
            if isinstance(stmt, ExportStatement):
                if stmt.symbol_name:
                    exported_symbols.add(stmt.symbol_name)
                elif stmt.declaration:
                    if isinstance(
                        stmt.declaration,
                        (VariableDeclaration, ConstantDeclaration, FunctionDeclaration, ClassDeclaration),
                    ):
                        exported_symbols.add(stmt.declaration.name)

        module_interp.interpret(ast)

        # Populate module exports
        if exported_symbols:
            for sym in exported_symbols:
                if sym in module_interp.globals.values:
                    module_obj.exports[sym] = module_interp.globals.values[sym]
        else:
            # If no explicit pathaau was used, export all non-builtin global symbols
            for k, v in module_interp.globals.values.items():
                if not hasattr(v, "_is_builtin"):
                    module_obj.exports[k] = v

        return module_obj


# Global loader instance
MODULE_LOADER = ModuleLoader()
