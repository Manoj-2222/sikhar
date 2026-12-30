import unittest
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from sikhar.pkg.manager import (
    load_manifest,
    load_lockfile,
    save_manifest,
    add_dependency,
    install_dependencies,
    publish_package,
)


class TestPackageManager(unittest.TestCase):
    def test_add_and_install_dependencies(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            manifest = root / "sikhar.toml"
            manifest.write_text(
                'name = "testpkg"\nversion = "1.0.0"\nmain = "src/main.sk"\n\n[dependencies]\n',
                encoding="utf-8",
            )

            # Add dependencies
            rc1 = add_dependency("nepal_utils", "^1.2.0", root_dir=root)
            self.assertEqual(rc1, 0)
            rc2 = add_dependency("himalaya_auth", "0.5.0", root_dir=root)
            self.assertEqual(rc2, 0)

            # Verify manifest
            data = load_manifest(manifest)
            self.assertEqual(data["name"], "testpkg")
            self.assertIn("nepal_utils", data["dependencies"])
            self.assertEqual(data["dependencies"]["nepal_utils"], "^1.2.0")
            self.assertEqual(data["dependencies"]["himalaya_auth"], "0.5.0")

            # Run install
            rc_install = install_dependencies(root_dir=root)
            self.assertEqual(rc_install, 0)

            # Verify installed package stubs
            pkg_file = root / ".sikhar" / "packages" / "nepal_utils" / "nepal_utils.sk"
            self.assertTrue(pkg_file.exists())
            self.assertIn("^1.2.0", pkg_file.read_text(encoding="utf-8"))

    def test_publish_package_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            manifest = root / "sikhar.toml"
            manifest.write_text(
                'name = "verified_module"\nversion = "1.0.0"\nmain = "main.sk"\n',
                encoding="utf-8",
            )
            # Create main entrypoint
            main_sk = root / "main.sk"
            main_sk.write_text('dekha "Sikhar Package"', encoding="utf-8")

            rc = publish_package(root_dir=root)
            self.assertEqual(rc, 0)
            dist_zip = root / "dist" / "verified_module-1.0.0.pyz"
            self.assertTrue(dist_zip.exists())

    def test_local_path_dependency_lockfile_and_import(self):
        from sikhar.lexer.lexer import Lexer
        from sikhar.parser.parser import Parser
        from sikhar.interpreter.interpreter import Interpreter
        from sikhar.vm.compiler import Compiler
        from sikhar.vm.vm import VM

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            lib_dir = base / "nep_math"
            lib_dir.mkdir()
            (lib_dir / "sikhar.toml").write_text(
                'name = "nep_math"\nversion = "0.1.0"\nmain = "index.sk"\n',
                encoding="utf-8",
            )
            (lib_dir / "index.sk").write_text(
                'pathaau kaam joda(a, b) { farka a + b }\n'
                'pathaau varg Pair {\n'
                '    nirmaan(x, y) {\n'
                '        badla yo.x = x\n'
                '        badla yo.y = y\n'
                '    }\n'
                '    kaam sum() { farka yo.x + yo.y }\n'
                '}\n',
                encoding="utf-8",
            )

            app_dir = base / "app"
            app_dir.mkdir()
            (app_dir / "sikhar.toml").write_text(
                'name = "myapp"\nversion = "1.0.0"\nmain = "main.sk"\n\n[dependencies]\n',
                encoding="utf-8",
            )
            self.assertEqual(add_dependency("nep_math", "path:../nep_math", root_dir=app_dir), 0)
            self.assertEqual(install_dependencies(root_dir=app_dir), 0)

            lock = load_lockfile(app_dir)
            self.assertIn("nep_math", lock["packages"])
            self.assertEqual(lock["packages"]["nep_math"]["source"], "path")
            self.assertEqual(len(lock["packages"]["nep_math"]["hash"]), 64)

            app_main = app_dir / "main.sk"
            app_code = (
                'aayaat nep_math\n'
                'dekha nep_math.joda(12, 30)\n'
                'rakha p = nep_math.Pair(4, 6)\n'
                'dekha p.sum()\n'
            )
            app_main.write_text(app_code, encoding="utf-8")

            tokens = Lexer(app_code, str(app_main)).tokenize()
            ast = Parser(tokens, app_code, str(app_main)).parse()

            ast_out: list[str] = []
            Interpreter(source=app_code, filename=str(app_main), output_fn=ast_out.append).interpret(ast)
            self.assertEqual(ast_out, ["42", "10"])

            vm_out: list[str] = []
            chunk = Compiler(str(app_main)).compile(ast)
            VM(source=app_code, filename=str(app_main), output_fn=vm_out.append).run(chunk)
            self.assertEqual(vm_out, ["42", "10"])

    def test_missing_path_dependency_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "sikhar.toml").write_text(
                'name = "broken"\nversion = "0.1.0"\n\n[dependencies]\nghost = "path:../does_not_exist"\n',
                encoding="utf-8",
            )
            self.assertEqual(install_dependencies(root_dir=root), 1)


if __name__ == "__main__":
    unittest.main()
