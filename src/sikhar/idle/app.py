"""
Sikhar Desktop IDLE Application (Tkinter)
Native editor with live Roman Nepali syntax highlighting, line numbers,
F5 Run Module, F9 Check/TypeCheck, formatter, and interactive `sk>` shell.
"""

import ctypes
import importlib.resources
import re
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List, Optional, Tuple

from .. import __version__
from ..errors.error_types import SikharError
from ..formatter.formatter import Formatter
from ..interpreter.interpreter import Interpreter
from ..lexer.lexer import Lexer
from ..parser.parser import Parser
from ..typecheck import check_program
from ..vm.compiler import Compiler
from ..vm.vm import VM

# Clean classic white / light IDLE theme (like Python IDLE)
BG_APP = "#f3f4f6"
BG_EDITOR = "#ffffff"
BG_GUTTER = "#f0f2f5"
BG_SHELL = "#ffffff"
BG_BAR = "#e5e7eb"
FG_TEXT = "#111827"
FG_MUTED = "#4b5563"
ACCENT = "#0284c7"

SYNTAX_PATTERNS: List[Tuple[str, str, str]] = [
    ("keyword", r"\b(?:rakha|bastu|sthayi|badla|yadi|athawa|natra|jaba|ko_lagi|ma|rok|jaari|kaam|farka|mila|koshish|samata|antya|fal|aayaat|pathaau|jaach|ra|wa|hoina|chaina|and|or|not)\b", "#b45309"),
    ("oop", r"\b(?:kaksha|varg|suruwat|nirmaan|sarne|gun|khulla|gupta|sthir|feri|niyam|adhuro|yo|parent)\b", "#7e22ce"),
    ("builtin", r"\b(?:dekha|sodha|lamba|lambai|prakaar|jod_suchi|hatau_suchi|khoj_suchi|thulo|sano|ghat|sankhya|dashamlav|paath)\b", "#0f766e"),
    ("const", r"\b(?:sacho|jutho|khali)\b", "#c2410c"),
    ("number", r"\b\d+(?:\.\d+)?\b", "#1d4ed8"),
    ("string", r'"(?:\\.|[^"\\])*"', "#15803d"),
    ("comment", r"#[^\n]*", "#6b7280"),
]

SAMPLE_CODE = """# Sikhar IDLE — Welcome!
# Press F5 to Run Module, F9 to Check/TypeCheck.

kaksha Manche {
    khulla gun naam = "Anjaan"
    suruwat(naam) {
        badla yo.naam = naam
    }
    kaam bol(msg = "Namaste!") {
        farka "{msg} Mero naam {yo.naam} ho."
    }
}

bastu ram = Manche("Ram")
dekha ram.bol()
"""


class SikharShellEngine:
    """Persistent interactive `sk>` REPL evaluator."""

    def __init__(self, output_fn: Callable[[str], None]):
        self.output_fn = output_fn
        self.interp = Interpreter(source="", filename="<shell>", output_fn=output_fn)

    def reset(self) -> None:
        self.interp = Interpreter(source="", filename="<shell>", output_fn=self.output_fn)

    def eval_line(self, code: str) -> Tuple[bool, str]:
        stripped = code.strip()
        if not stripped:
            return True, ""
        try:
            tokens = Lexer(stripped, "<shell>").tokenize()
            ast = Parser(tokens, stripped, "<shell>").parse()
            result = self.interp.interpret(ast)
            if result is not None and not stripped.startswith(("dekha", "rakha", "bastu", "sthayi", "badla", "kaam", "kaksha", "varg")):
                return True, repr(result)
            return True, ""
        except SikharError as err:
            return False, f"{err.error_type_name}: {err.message}"
        except Exception as exc:
            return False, str(exc)


class SikharIDLE:
    def __init__(self, root: tk.Tk, initial_file: Optional[str] = None):
        self.root = root
        self.root.title(f"Sikhar IDLE v{__version__} — Untitled.sk")
        self.root.geometry("1040x700")
        self.root.configure(bg=BG_APP)
        self._apply_window_icon()

        self.current_file: Optional[Path] = None
        self.engine_var = tk.StringVar(value="VM")
        self.shell_engine = SikharShellEngine(output_fn=lambda s: self._append_shell(s + "\n", "stdout"))
        self.shell_input_start = "1.0"

        self._build_menu()
        self._build_toolbar()
        self._build_panes()
        self._build_statusbar()
        self._bind_shortcuts()

        if initial_file and Path(initial_file).exists():
            self._open_path(Path(initial_file))
        else:
            self.editor.insert("1.0", SAMPLE_CODE)
            self._highlight_syntax()
            self._update_line_numbers()

        self._print_shell_banner()

    def _apply_window_icon(self) -> None:
        """Apply Sikhar's mountain-peak + peace icon so Windows never shows Python's icon."""
        try:
            assets_pkg = importlib.resources.files("sikhar.assets")
            ico_res = assets_pkg.joinpath("sikhar.ico")
            if ico_res.is_file():
                ico_bytes = ico_res.read_bytes()
                ico_path = Path(tempfile.gettempdir()) / "sikhar_logo.ico"
                if not ico_path.exists() or ico_path.stat().st_size != len(ico_bytes):
                    ico_path.write_bytes(ico_bytes)
                self.root.iconbitmap(default=str(ico_path))
        except Exception:
            pass
        try:
            assets_pkg = importlib.resources.files("sikhar.assets")
            png_res = assets_pkg.joinpath("sikhar.png")
            if png_res.is_file():
                png_bytes = png_res.read_bytes()
                png_path = Path(tempfile.gettempdir()) / "sikhar_logo.png"
                if not png_path.exists() or png_path.stat().st_size != len(png_bytes):
                    png_path.write_bytes(png_bytes)
                self._icon_photo = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root, bg=BG_BAR, fg=FG_TEXT, activebackground="#0284c7", activeforeground="#fff")

        file_m = tk.Menu(menubar, tearoff=0)
        file_m.add_command(label="New File", accelerator="Ctrl+N", command=self.new_file)
        file_m.add_command(label="Open…", accelerator="Ctrl+O", command=self.open_file)
        file_m.add_command(label="Save", accelerator="Ctrl+S", command=self.save_file)
        file_m.add_command(label="Save As…", command=self.save_file_as)
        file_m.add_separator()
        file_m.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_m)

        edit_m = tk.Menu(menubar, tearoff=0)
        edit_m.add_command(label="Format Code", accelerator="Ctrl+Shift+F", command=self.format_code)
        edit_m.add_separator()
        edit_m.add_command(label="Clear Shell", command=self.clear_shell)
        edit_m.add_command(label="Restart Shell", command=self.restart_shell)
        menubar.add_cascade(label="Edit", menu=edit_m)

        run_m = tk.Menu(menubar, tearoff=0)
        run_m.add_command(label="Run Module", accelerator="F5", command=self.run_module)
        run_m.add_command(label="Check Syntax & Types", accelerator="F9", command=self.check_module)
        run_m.add_separator()
        run_m.add_command(label="Build .wasm", command=self.build_wasm)
        menubar.add_cascade(label="Run", menu=run_m)

        help_m = tk.Menu(menubar, tearoff=0)
        help_m.add_command(label="Nepali Keywords Guide", command=self.show_help)
        menubar.add_cascade(label="Help", menu=help_m)

        self.root.config(menu=menubar)

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self.root, bg=BG_BAR, height=38, bd=1, relief="flat")
        bar.pack(fill="x", side="top")

        def btn(label: str, cmd: Callable, bg: str = "#ffffff", fg: str = FG_TEXT) -> tk.Button:
            b = tk.Button(
                bar,
                text=label,
                command=cmd,
                bg=bg,
                fg=fg,
                activebackground="#bae6fd",
                activeforeground="#0c4a6e",
                relief="solid",
                bd=1,
                padx=10,
                pady=3,
                font=("Segoe UI", 9),
                cursor="hand2",
            )
            b.pack(side="left", padx=4, pady=5)
            return b

        btn("📄 New", self.new_file)
        btn("📂 Open", self.open_file)
        btn("💾 Save", self.save_file)
        btn("✨ Format", self.format_code)

        sep = tk.Frame(bar, bg="#cbd5e1", width=1, height=22)
        sep.pack(side="left", padx=6, pady=6)

        tk.Label(bar, text="Engine:", bg=BG_BAR, fg=FG_MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(2, 4))
        eng = ttk.Combobox(bar, textvariable=self.engine_var, values=["VM", "AST"], width=6, state="readonly")
        eng.pack(side="left", padx=(0, 8))

        btn("⚙ Check (F9)", self.check_module, bg="#0f766e", fg="#ffffff")
        btn("▶ Run (F5)", self.run_module, bg="#0284c7", fg="#ffffff")
        btn("🧹 Clear", self.clear_shell)

    def _build_panes(self) -> None:
        paned = tk.PanedWindow(self.root, orient="vertical", bg="#d1d5db", sashwidth=5, sashrelief="flat")
        paned.pack(fill="both", expand=True)

        # Top: Editor with line number gutter
        ed_frame = tk.Frame(paned, bg=BG_EDITOR)
        self.gutter = tk.Text(
            ed_frame,
            width=5,
            padx=6,
            pady=8,
            bg=BG_GUTTER,
            fg="#6b7280",
            font=("Consolas", 12),
            relief="flat",
            state="disabled",
            takefocus=0,
        )
        self.gutter.pack(side="left", fill="y")

        ed_scroll = tk.Scrollbar(ed_frame)
        ed_scroll.pack(side="right", fill="y")

        self.editor = tk.Text(
            ed_frame,
            bg=BG_EDITOR,
            fg=FG_TEXT,
            insertbackground="#111827",
            selectbackground="#bfdbfe",
            selectforeground="#111827",
            font=("Consolas", 12),
            undo=True,
            wrap="none",
            padx=10,
            pady=8,
            relief="flat",
            yscrollcommand=self._on_editor_scroll,
        )
        self.editor.pack(side="left", fill="both", expand=True)
        ed_scroll.config(command=self._scroll_editor_and_gutter)

        for tag, _pattern, color in SYNTAX_PATTERNS:
            self.editor.tag_configure(tag, foreground=color)

        self.editor.bind("<KeyRelease>", self._on_editor_change)
        self.editor.bind("<ButtonRelease-1>", lambda _e: self._update_cursor())
        self.editor.bind("<Tab>", self._insert_spaces)

        paned.add(ed_frame, height=420)

        # Bottom: Interactive Sikhar Shell
        shell_frame = tk.Frame(paned, bg=BG_SHELL)
        shell_header = tk.Label(
            shell_frame,
            text="  Sikhar Interactive Shell (sk>) — Press Enter to execute",
            bg="#e5e7eb",
            fg="#0369a1",
            anchor="w",
            font=("Segoe UI", 9, "bold"),
            pady=4,
        )
        shell_header.pack(fill="x")

        sh_scroll = tk.Scrollbar(shell_frame)
        sh_scroll.pack(side="right", fill="y")

        self.shell = tk.Text(
            shell_frame,
            bg=BG_SHELL,
            fg=FG_TEXT,
            insertbackground="#111827",
            selectbackground="#bfdbfe",
            font=("Consolas", 11),
            relief="flat",
            padx=10,
            pady=6,
            yscrollcommand=sh_scroll.set,
        )
        self.shell.pack(fill="both", expand=True)
        sh_scroll.config(command=self.shell.yview)

        self.shell.tag_configure("banner", foreground="#0369a1")
        self.shell.tag_configure("prompt", foreground="#b45309")
        self.shell.tag_configure("stdout", foreground="#15803d")
        self.shell.tag_configure("error", foreground="#dc2626")
        self.shell.tag_configure("info", foreground="#2563eb")

        self.shell.bind("<Return>", self._on_shell_return)
        self.shell.bind("<BackSpace>", self._on_shell_backspace)

        paned.add(shell_frame, height=230)

    def _build_statusbar(self) -> None:
        sb = tk.Frame(self.root, bg="#e5e7eb", height=24)
        sb.pack(fill="x", side="bottom")
        self.status_lbl = tk.Label(sb, text="Ready", bg="#e5e7eb", fg=FG_MUTED, font=("Segoe UI", 9), padx=10)
        self.status_lbl.pack(side="left")
        self.cursor_lbl = tk.Label(sb, text="Ln 1, Col 1  |  UTF-8  |  Sikhar (.sk)", bg="#e5e7eb", fg=FG_MUTED, font=("Segoe UI", 9), padx=10)
        self.cursor_lbl.pack(side="right")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<F5>", lambda _e: self.run_module())
        self.root.bind("<F9>", lambda _e: self.check_module())
        self.root.bind("<Control-n>", lambda _e: self.new_file())
        self.root.bind("<Control-o>", lambda _e: self.open_file())
        self.root.bind("<Control-s>", lambda _e: self.save_file())
        self.root.bind("<Control-Shift-F>", lambda _e: self.format_code())

    # Editor helpers
    def _on_editor_scroll(self, *args) -> None:
        self.gutter.yview_moveto(args[0])

    def _scroll_editor_and_gutter(self, *args) -> None:
        self.editor.yview(*args)
        self.gutter.yview(*args)

    def _insert_spaces(self, _event) -> str:
        self.editor.insert("insert", "    ")
        return "break"

    def _on_editor_change(self, _event=None) -> None:
        self._update_line_numbers()
        self._update_cursor()
        self._highlight_syntax()

    def _update_cursor(self) -> None:
        line, col = self.editor.index("insert").split(".")
        self.cursor_lbl.config(text=f"Ln {line}, Col {int(col) + 1}  |  UTF-8  |  Sikhar (.sk)")

    def _update_line_numbers(self) -> None:
        line_count = int(self.editor.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, line_count + 1))
        self.gutter.config(state="normal")
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", nums)
        self.gutter.config(state="disabled")

    def _highlight_syntax(self) -> None:
        content = self.editor.get("1.0", "end-1c")
        for tag, _pattern, _color in SYNTAX_PATTERNS:
            self.editor.tag_remove(tag, "1.0", "end")
        for tag, pattern, _color in SYNTAX_PATTERNS:
            for match in re.finditer(pattern, content):
                start = f"1.0+{match.start()}c"
                end = f"1.0+{match.end()}c"
                self.editor.tag_add(tag, start, end)

    # Shell helpers
    def _append_shell(self, text: str, tag: str = "") -> None:
        self.shell.insert("end", text, tag)
        self.shell.see("end")

    def _print_shell_banner(self) -> None:
        self._append_shell(f"Sikhar v{__version__} IDLE Shell (Zero External Dependencies)\n", "banner")
        self._append_shell("Press F5 to run editor, F9 to check types, or type commands below.\n\n", "info")
        self._insert_prompt()

    def _insert_prompt(self) -> None:
        self._append_shell("sk> ", "prompt")
        self.shell_input_start = self.shell.index("insert")
        self.shell.see("end")

    def _on_shell_backspace(self, _event) -> Optional[str]:
        if self.shell.compare("insert", "<=", self.shell_input_start):
            return "break"
        return None

    def _on_shell_return(self, _event) -> str:
        cmd = self.shell.get(self.shell_input_start, "end-1c")
        self._append_shell("\n")
        low = cmd.strip().lower()
        if low == "clear":
            self.clear_shell()
            return "break"
        if low == "help":
            self.show_help()
            self._insert_prompt()
            return "break"

        ok, out = self.shell_engine.eval_line(cmd)
        if out:
            self._append_shell(out + "\n", "stdout" if ok else "error")
        self._insert_prompt()
        return "break"

    def clear_shell(self) -> None:
        self.shell.delete("1.0", "end")
        self._insert_prompt()

    def restart_shell(self) -> None:
        self.shell_engine.reset()
        self._append_shell("\n================ RESTART: Shell ================\n", "info")
        self._insert_prompt()

    # File actions
    def new_file(self) -> None:
        self.current_file = None
        self.editor.delete("1.0", "end")
        self.root.title(f"Sikhar IDLE v{__version__} — Untitled.sk")
        self._on_editor_change()

    def open_file(self) -> None:
        path_str = filedialog.askopenfilename(filetypes=[("Sikhar Files", "*.sk"), ("All Files", "*.*")])
        if path_str:
            self._open_path(Path(path_str))

    def _open_path(self, path: Path) -> None:
        try:
            content = path.read_text(encoding="utf-8")
            self.current_file = path
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", content)
            self.root.title(f"Sikhar IDLE v{__version__} — {path.name}")
            self._on_editor_change()
            self.status_lbl.config(text=f"Opened {path}")
        except Exception as exc:
            messagebox.showerror("Open Error", str(exc))

    def save_file(self) -> None:
        if self.current_file is None:
            self.save_file_as()
            return
        self.current_file.write_text(self.editor.get("1.0", "end-1c") + "\n", encoding="utf-8")
        self.status_lbl.config(text=f"Saved {self.current_file.name}")

    def save_file_as(self) -> None:
        path_str = filedialog.asksaveasfilename(defaultextension=".sk", filetypes=[("Sikhar Files", "*.sk"), ("All Files", "*.*")])
        if path_str:
            self.current_file = Path(path_str)
            self.save_file()
            self.root.title(f"Sikhar IDLE v{__version__} — {self.current_file.name}")

    def format_code(self) -> None:
        src = self.editor.get("1.0", "end-1c")
        try:
            formatted = Formatter().format_code(src, str(self.current_file or "<idle>"))
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", formatted)
            self._on_editor_change()
            self.status_lbl.config(text="Formatted code")
        except SikharError as err:
            self._append_shell(f"\n[Format Error] Line {err.line}: {err.message}\n", "error")
            self._insert_prompt()

    # Execution actions
    def check_module(self) -> None:
        src = self.editor.get("1.0", "end-1c")
        fname = str(self.current_file or "<idle>")
        self._append_shell("\n--- Check Syntax & Types ---\n", "info")
        try:
            tokens = Lexer(src, fname).tokenize()
            ast = Parser(tokens, src, fname).parse()
            type_errors = check_program(ast, source=src, filename=fname)
            if type_errors:
                for e in type_errors:
                    self._append_shell(f"[Line {e.line}] TypeError: {e.message}\n", "error")
                self.status_lbl.config(text=f"Check failed ({len(type_errors)} error(s))")
            else:
                self._append_shell("OK — No syntax or type errors!\n", "stdout")
                self.status_lbl.config(text="Check OK")
        except SikharError as err:
            self._append_shell(f"[Line {err.line}] {err.error_type_name}: {err.message}\n", "error")
            self.status_lbl.config(text="Syntax error")
        self._insert_prompt()

    def run_module(self) -> None:
        src = self.editor.get("1.0", "end-1c")
        fname = str(self.current_file or "<idle>")
        mode = self.engine_var.get()
        self._append_shell(f"\n=== RUN ({mode}): {self.current_file.name if self.current_file else 'Untitled.sk'} ===\n", "info")
        t0 = time.perf_counter()
        try:
            tokens = Lexer(src, fname).tokenize()
            ast = Parser(tokens, src, fname).parse()
            type_errors = check_program(ast, source=src, filename=fname)
            if type_errors:
                for e in type_errors:
                    self._append_shell(f"[Line {e.line}] TypeError: {e.message}\n", "error")
                self.status_lbl.config(text="Type check failed")
                self._insert_prompt()
                return

            if mode == "AST":
                Interpreter(source=src, filename=fname, output_fn=lambda s: self._append_shell(s + "\n", "stdout")).interpret(ast)
            else:
                chunk = Compiler(fname).compile(ast)
                VM(source=src, filename=fname, output_fn=lambda s: self._append_shell(s + "\n", "stdout")).run(chunk)

            dt = (time.perf_counter() - t0) * 1000
            self.status_lbl.config(text=f"Finished on {mode} in {dt:.1f} ms")
        except SikharError as err:
            self._append_shell(f"[Line {err.line}] {err.error_type_name}: {err.message}\n", "error")
            self.status_lbl.config(text="Runtime error")
        except Exception as exc:
            self._append_shell(f"Error: {exc}\n", "error")
            self.status_lbl.config(text="Error")
        self._insert_prompt()

    def build_wasm(self) -> None:
        src = self.editor.get("1.0", "end-1c")
        out_str = filedialog.asksaveasfilename(defaultextension=".wasm", filetypes=[("WebAssembly", "*.wasm")])
        if not out_str:
            return
        try:
            from ..wasm import compile_source_to_wasm
            data = compile_source_to_wasm(src, str(self.current_file or "<idle>"))
            Path(out_str).write_bytes(data)
            self._append_shell(f"\nCompiled WebAssembly: {out_str} ({len(data)} bytes)\n", "stdout")
            self.status_lbl.config(text=f"Built {Path(out_str).name} ({len(data)} B)")
        except Exception as exc:
            self._append_shell(f"\nWASM Compile Error: {exc}\n", "error")
        self._insert_prompt()

    def show_help(self) -> None:
        messagebox.showinfo(
            "Sikhar Roman Nepali Keywords",
            "Variables: rakha, bastu, sthayi, badla\n"
            "I/O: dekha, sodha\n"
            "Conditions: yadi, athawa, natra, mila\n"
            "Loops: jaba, ko_lagi ... ma ..., rok, jaari\n"
            "Functions: kaam, farka\n"
            "Errors: koshish, samata, antya, fal\n"
            "Logical: ra, wa, hoina, chaina\n"
            "OOP: kaksha, bastu, suruwat, sarne, gun,\n"
            "     khulla, gupta, yo, parent, sthir, feri,\n"
            "     niyam, adhuro\n\n"
            "Shortcuts:\n"
            "  F5  — Run Module\n"
            "  F9  — Check Syntax & Types\n"
            "  Ctrl+S — Save | Ctrl+Shift+F — Format",
        )


def launch_idle(initial_file: Optional[str] = None) -> int:
    # Give Windows taskbar Sikhar's own AppUserModelID so Python's icon is never grouped/shown
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Sikhar.ProgrammingLanguage.IDLE")
        except Exception:
            pass
    root = tk.Tk()
    SikharIDLE(root, initial_file=initial_file)
    root.mainloop()
    return 0
