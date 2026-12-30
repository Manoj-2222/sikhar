"""
Sikhar Bytecode Chunk & Bytecode Function
Containers for bytecode instructions, constant pools, and debug metadata.
"""

from typing import Any, List, Tuple, Optional


class Chunk:
    def __init__(self, filename: str = "<stdin>"):
        self.filename: str = filename
        self.code: List[int] = []
        self.constants: List[Any] = []
        self.lines: List[Tuple[int, int]] = []  # (line, column) for each instruction byte

    @property
    def count(self) -> int:
        return len(self.code)

    def write_byte(self, byte_val: int, line: int = 1, column: int = 1) -> int:
        idx = len(self.code)
        self.code.append(byte_val & 0xFF)
        self.lines.append((line, column))
        return idx

    def write_short(self, short_val: int, line: int = 1, column: int = 1) -> int:
        idx = len(self.code)
        self.write_byte((short_val >> 8) & 0xFF, line, column)
        self.write_byte(short_val & 0xFF, line, column)
        return idx

    def patch_short(self, offset: int, short_val: int) -> None:
        self.code[offset] = (short_val >> 8) & 0xFF
        self.code[offset + 1] = short_val & 0xFF

    def read_short(self, offset: int) -> int:
        return (self.code[offset] << 8) | self.code[offset + 1]

    def add_constant(self, val: Any) -> int:
        # Deduplicate primitive constants
        if isinstance(val, (int, float, str, bool)) or val is None:
            for idx, existing in enumerate(self.constants):
                if type(existing) is type(val) and existing == val:
                    return idx

        self.constants.append(val)
        return len(self.constants) - 1

    def get_line_col(self, offset: int) -> Tuple[int, int]:
        if 0 <= offset < len(self.lines):
            return self.lines[offset]
        return (1, 1)


from ..interpreter.values import SikharCallable


class UpvalueObj:
    """Runtime cell representing a captured lexical variable."""

    __slots__ = ("location", "closed_value", "is_closed")

    def __init__(self, location: int):
        self.location: int = location
        self.closed_value: Any = None
        self.is_closed: bool = False

    def get(self, stack: List[Any]) -> Any:
        if self.is_closed:
            return self.closed_value
        return stack[self.location]

    def set(self, stack: List[Any], value: Any) -> None:
        if self.is_closed:
            self.closed_value = value
        else:
            stack[self.location] = value

    def close(self, stack: List[Any]) -> None:
        if not self.is_closed:
            if 0 <= self.location < len(stack):
                self.closed_value = stack[self.location]
            self.is_closed = True


class BytecodeFunction(SikharCallable):
    """Compiled function stored as a constant in a chunk or instantiated as a closure."""

    def __init__(
        self,
        name: str,
        arity: int,
        param_names: Optional[List[str]] = None,
        chunk: Optional[Chunk] = None,
        captured_names: Optional[List[str]] = None,
        upvalue_count: int = 0,
        upvalues: Optional[List[UpvalueObj]] = None,
        defaults: Optional[List[Any]] = None,
    ):
        self.name: str = name
        self._arity: int = arity
        self.param_names: List[str] = param_names or []
        self.chunk: Chunk = chunk if chunk is not None else Chunk()
        self.globals: Optional[dict[str, Any]] = None
        self.captured_names: List[str] = list(captured_names) if captured_names else []
        self.upvalue_count: int = upvalue_count
        self.upvalues: List[UpvalueObj] = list(upvalues) if upvalues else []
        self.defaults: List[Any] = list(defaults) if defaults else []  # Trailing default arg values

    @property
    def arity(self) -> int:
        return self._arity

    @property
    def min_arity(self) -> int:
        return self._arity - len(self.defaults)

    def call(self, interpreter_or_vm: Any, arguments: List[Any], line: int = 1, column: int = 1) -> Any:
        if hasattr(interpreter_or_vm, "call_function"):
            return interpreter_or_vm.call_function(self, arguments, line=line, column=column)
        from .vm import VM
        vm = VM(filename=getattr(interpreter_or_vm, "filename", "<bytecode>"))
        if hasattr(interpreter_or_vm, "globals") and isinstance(interpreter_or_vm.globals, dict):
            vm.globals.update(interpreter_or_vm.globals)
        return vm.call_function(self, arguments, line=line, column=column)

    def __repr__(self) -> str:
        return f"<kaam {self.name} (bytecode, arity={self.arity})>"

