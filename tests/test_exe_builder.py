"""
Tests for Sikhar Native Windows Executable (.exe) Builder.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sikhar.builder.exe import build_program_exe, find_csc


class TestExeBuilder(unittest.TestCase):
    @unittest.skipUnless(find_csc() is not None, "Windows built-in csc.exe not available")
    def test_build_and_run_program_exe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            src = root / "hello_exe.sk"
            src.write_text('dekha "Namaste from Sikhar EXE!"\n', encoding="utf-8")
            out_exe = root / "hello_exe.exe"

            built = build_program_exe(str(src), str(out_exe), use_vm=True)
            self.assertTrue(built.exists())
            self.assertEqual(built.read_bytes()[:2], b"MZ")  # Valid Windows PE header

            proc = subprocess.run([str(built)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "Namaste from Sikhar EXE!")


if __name__ == "__main__":
    unittest.main()
