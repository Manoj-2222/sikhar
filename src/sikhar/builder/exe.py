"""
Sikhar Native Windows Executable (.exe) Builder.
Uses Windows's built-in .NET C# compiler (`csc.exe`) — zero downloads, zero pip installs!
Embeds a compiled `.pyz` Sikhar bundle directly inside a single standalone PE `.exe`.
"""

import hashlib
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

_CSC_CANDIDATES = [
    r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
]


def find_csc() -> Optional[Path]:
    for cand in _CSC_CANDIDATES:
        p = Path(cand)
        if p.exists():
            return p
    return None


def _get_sikhar_source_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def _pack_sikhar_runtime_pyz(target_pyz: Path, entrypoint: str = "cli") -> Path:
    """Package the full Sikhar runtime into a self-contained .pyz."""
    sikhar_root = _get_sikhar_source_dir()
    if entrypoint == "idle":
        main_py = """import sys
from sikhar.idle.app import launch_idle
if __name__ == "__main__":
    initial = sys.argv[1] if len(sys.argv) >= 2 else None
    sys.exit(launch_idle(initial_file=initial))
"""
    else:
        main_py = """import sys
from sikhar.cli.main import main
if __name__ == "__main__":
    sys.exit(main())
"""
    target_pyz.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target_pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("__main__.py", main_py)
        for root, dirs, files in os.walk(sikhar_root):
            dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
            for file in files:
                if file.endswith((".py", ".sk", ".json", ".txt", ".html", ".ico", ".png")):
                    full = Path(root) / file
                    rel = full.relative_to(sikhar_root)
                    zf.write(full, str(Path("sikhar") / rel).replace("\\", "/"))
    return target_pyz


def _compile_embedded_exe(pyz_path: Path, output_exe: Path, gui: bool = False) -> Path:
    """Embed `pyz_path` + Sikhar logo icon inside a native Windows `.exe` via csc.exe."""
    csc = find_csc()
    if csc is None:
        raise RuntimeError("Windows built-in csc.exe not found.")

    ico_path = _get_sikhar_source_dir() / "assets" / "sikhar.ico"
    pyz_bytes = pyz_path.read_bytes()
    digest = hashlib.sha256(pyz_bytes).hexdigest()[:16]
    output_exe.parent.mkdir(parents=True, exist_ok=True)
    runner_exe = "pythonw" if gui else "python"
    no_window = "true" if gui else "false"
    target_kind = "/target:winexe" if gui else "/target:exe"

    cs_source = f"""
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

class SikharLauncher {{
    static string QuoteArg(string arg) {{
        if (string.IsNullOrEmpty(arg)) return "\\\"\\\"";
        if (arg.IndexOfAny(new char[] {{ ' ', '\\t', '\\n', '\\v', '\\\"' }}) < 0) return arg;
        var sb = new StringBuilder();
        sb.Append('\\\"');
        for (int i = 0; i < arg.Length; i++) {{
            int bs = 0;
            while (i < arg.Length && arg[i] == '\\\\') {{ bs++; i++; }}
            if (i == arg.Length) {{
                sb.Append('\\\\', bs * 2);
                break;
            }}
            if (arg[i] == '\\\"') {{
                sb.Append('\\\\', bs * 2 + 1);
                sb.Append('\\\"');
            }} else {{
                sb.Append('\\\\', bs);
                sb.Append(arg[i]);
            }}
        }}
        sb.Append('\\\"');
        return sb.ToString();
    }}

    static int Main(string[] args) {{
        try {{
            string cacheDir = Path.Combine(Path.GetTempPath(), "sikhar_runtime");
            Directory.CreateDirectory(cacheDir);
            string pyzPath = Path.Combine(cacheDir, "sikhar_{digest}.pyz");
            if (!File.Exists(pyzPath)) {{
                using (Stream res = Assembly.GetExecutingAssembly().GetManifestResourceStream("sikhar.pyz")) {{
                    if (res == null) {{
                        Console.Error.WriteLine("Sikhar launcher error: embedded runtime missing.");
                        return 1;
                    }}
                    using (FileStream fs = new FileStream(pyzPath, FileMode.Create, FileAccess.Write, FileShare.Read)) {{
                        res.CopyTo(fs);
                    }}
                }}
            }}

            var sb = new StringBuilder();
            sb.Append(QuoteArg(pyzPath));
            foreach (string a in args) {{
                sb.Append(' ');
                sb.Append(QuoteArg(a));
            }}

            var psi = new ProcessStartInfo {{
                FileName = "{runner_exe}",
                Arguments = sb.ToString(),
                UseShellExecute = false,
                CreateNoWindow = {no_window},
            }};

            using (Process p = Process.Start(psi)) {{
                p.WaitForExit();
                return p.ExitCode;
            }}
        }} catch (Exception ex) {{
            Console.Error.WriteLine("Sikhar launcher error: " + ex.Message);
            return 1;
        }}
    }}
}}
"""

    with tempfile.TemporaryDirectory() as tmp:
        cs_file = Path(tmp) / "launcher.cs"
        cs_file.write_text(cs_source, encoding="utf-8")
        cmd = [
            str(csc),
            "/nologo",
            target_kind,
            "/optimize+",
            f"/out:{output_exe}",
            f"/resource:{pyz_path},sikhar.pyz",
        ]
        if ico_path.exists():
            cmd.append(f"/win32icon:{ico_path}")
        cmd.append(str(cs_file))
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"csc.exe failed:\n{proc.stdout}\n{proc.stderr}")

    return output_exe


def build_sikhar_platform_exe(output_path: str = "dist/sikhar.exe") -> Path:
    """Build the standalone single-file Sikhar platform executable (`dist/sikhar.exe`)."""
    out = Path(output_path).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        pyz_path = Path(tmp) / "sk.pyz"
        _pack_sikhar_runtime_pyz(pyz_path, entrypoint="cli")
        return _compile_embedded_exe(pyz_path, out)


def build_sikhar_idle_exe(output_path: str = "dist/sikhar-idle.exe") -> Path:
    """Build the standalone single-file GUI Sikhar IDLE launcher (`dist/sikhar-idle.exe`)."""
    out = Path(output_path).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        pyz_path = Path(tmp) / "sikhar_idle.pyz"
        _pack_sikhar_runtime_pyz(pyz_path, entrypoint="idle")
        return _compile_embedded_exe(pyz_path, out, gui=True)


def build_program_exe(entry_file: str, output_path: Optional[str] = None, use_vm: bool = True) -> Path:
    """Compile a single `.sk` program into a standalone single-file Windows `.exe`."""
    from .bundle import build_standalone

    entry = Path(entry_file).resolve()
    out_exe = entry.with_suffix(".exe") if output_path is None else Path(output_path).resolve()
    if out_exe.suffix.lower() != ".exe":
        out_exe = out_exe.with_suffix(".exe")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_pyz = Path(tmp) / "app.pyz"
        pyz_path, _ = build_standalone(
            str(entry),
            output_path=str(tmp_pyz),
            use_vm=use_vm,
            create_wrapper=False,
        )
        return _compile_embedded_exe(pyz_path, out_exe)
