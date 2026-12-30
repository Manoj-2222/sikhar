"""
Sikhar Runtime Values & Signals
Defines how values behave and how control flow signals propagate.
"""

from typing import Any, Callable, List, Optional
from ..parser.ast_nodes import FunctionDeclaration
from .environment import Environment


class ReturnSignal(Exception):
    """Signal used by 'farka' to unwind call stack with return value."""
    def __init__(self, value: Any):
        self.value = value


class BreakSignal(Exception):
    """Signal used by 'rok' to exit loops."""
    pass


class ContinueSignal(Exception):
    """Signal used by 'jaari' to proceed to next loop iteration."""
    pass


class SikharCallable:
    """Base interface for callable objects in Sikhar."""
    def call(self, interpreter: Any, arguments: List[Any], line: int, column: int) -> Any:
        raise NotImplementedError

    @property
    def arity(self) -> int:
        return 0


class SikharFunction(SikharCallable):
    """User-defined Sikhar function."""
    def __init__(self, declaration: FunctionDeclaration, closure: Environment):
        self.declaration = declaration
        self.closure = closure

    @property
    def name(self) -> str:
        return self.declaration.name

    @property
    def arity(self) -> int:
        return len(self.declaration.parameters)

    @property
    def min_arity(self) -> int:
        defaults = getattr(self.declaration, "defaults", None) or {}
        return len(self.declaration.parameters) - len(defaults)

    def call(self, interpreter: Any, arguments: List[Any], line: int, column: int) -> Any:
        func_env = Environment(parent=self.closure)
        defaults = getattr(self.declaration, "defaults", None) or {}
        for idx, param in enumerate(self.declaration.parameters):
            if idx < len(arguments):
                func_env.define(param, arguments[idx])
            elif param in defaults:
                prev_env = interpreter.current_env
                interpreter.current_env = func_env
                try:
                    val = interpreter.evaluate(defaults[param])
                finally:
                    interpreter.current_env = prev_env
                func_env.define(param, val)

        try:
            interpreter.execute_block(self.declaration.body, func_env)
        except ReturnSignal as ret:
            return ret.value

        return None

    def __repr__(self) -> str:
        return f"<kaam {self.declaration.name}>"


class BuiltinFunction(SikharCallable):
    """Built-in function implemented in Python."""
    def __init__(self, name: str, fn: Callable[..., Any], arity: Optional[int] = None):
        self._name = name
        self._fn = fn
        self._arity = arity

    @property
    def name(self) -> str:
        return self._name

    @property
    def arity(self) -> int:
        return self._arity if self._arity is not None else -1

    def call(self, interpreter: Any, arguments: List[Any], line: int, column: int) -> Any:
        return self._fn(interpreter, arguments, line, column)

    def __repr__(self) -> str:
        return f"<built-in kaam {self._name}>"


class SikharModule:
    """A module containing exported functions, variables, and constants."""
    def __init__(self, name: str, exports: dict[str, Any]):
        self.name = name
        self.exports = exports

    def get_member(self, member_name: str, line: int = 1, col: int = 1, filename: str = "<stdin>") -> Any:
        if member_name in self.exports:
            return self.exports[member_name]
        from ..errors.error_types import SikharNameError
        raise SikharNameError(
            f"Module '{self.name}' has no member named '{member_name}'",
            filename=filename,
            line=line,
            column=col,
        )

    def set_member(self, member_name: str, val: Any) -> None:
        self.exports[member_name] = val

    def __getitem__(self, key: str) -> Any:
        return self.exports[key]

    def __contains__(self, key: str) -> bool:
        return key in self.exports

    def __repr__(self) -> str:
        return f"<module '{self.name}'>"


class SikharBoundMethod(SikharCallable):
    """A method bound to a specific SikharInstance (`yo`). Works in both AST and VM."""
    def __init__(self, instance: "SikharInstance", method: SikharCallable):
        self.instance = instance
        self.method = method

    @property
    def name(self) -> str:
        return getattr(self.method, "name", "<method>")

    @property
    def arity(self) -> int:
        if isinstance(self.method, SikharFunction):
            return self.method.arity
        # Bytecode methods include 'yo' as their implicit first parameter
        return max(0, self.method.arity - 1)

    @property
    def min_arity(self) -> int:
        if isinstance(self.method, SikharFunction):
            return self.method.min_arity
        return max(0, self.method.min_arity - 1)

    def call(self, interpreter_or_vm: Any, arguments: List[Any], line: int = 1, column: int = 1) -> Any:
        if isinstance(self.method, SikharFunction):
            bound_env = Environment(parent=self.method.closure)
            bound_env.define("yo", self.instance)
            defaults = getattr(self.method.declaration, "defaults", None) or {}
            for idx, param in enumerate(self.method.declaration.parameters):
                if idx < len(arguments):
                    bound_env.define(param, arguments[idx])
                elif param in defaults:
                    prev_env = interpreter_or_vm.current_env
                    interpreter_or_vm.current_env = bound_env
                    try:
                        val = interpreter_or_vm.evaluate(defaults[param])
                    finally:
                        interpreter_or_vm.current_env = prev_env
                    bound_env.define(param, val)
            try:
                interpreter_or_vm.execute_block(self.method.declaration.body, bound_env)
            except ReturnSignal as ret:
                return ret.value
            return None
        # VM BytecodeFunction: prepend `yo` instance as first argument
        return self.method.call(interpreter_or_vm, [self.instance, *arguments], line=line, column=column)

    def __repr__(self) -> str:
        return f"<kaam {self.instance.klass.name}.{self.name}>"


class SikharInterface:
    """An interface contract declared with 'niyam'."""
    def __init__(self, name: str, required_methods: List[tuple[str, int]]):
        self.name = name
        self.required_methods = list(required_methods)

    def __repr__(self) -> str:
        return f"<niyam {self.name}>"


class SikharClass(SikharCallable):
    """A user-defined Sikhar class declared with 'kaksha' or 'varg'."""
    def __init__(
        self,
        name: str,
        methods: Optional[dict[str, SikharCallable]] = None,
        constructor: Optional[SikharCallable] = None,
        superclass: Optional["SikharClass"] = None,
        static_members: Optional[dict[str, Any]] = None,
        private_members: Optional[set[str]] = None,
        default_fields: Optional[dict[str, Any]] = None,
        abstract_methods: Optional[set[str]] = None,
        is_abstract: bool = False,
    ):
        self.name = name
        self.methods: dict[str, SikharCallable] = dict(methods) if methods else {}
        self.constructor: Optional[SikharCallable] = constructor
        self.superclass: Optional[SikharClass] = superclass
        self.static_members: dict[str, Any] = dict(static_members) if static_members else {}
        self.private_members: set[str] = set(private_members) if private_members else set()
        self.default_fields: dict[str, Any] = dict(default_fields) if default_fields else {}
        self.abstract_methods: set[str] = set(abstract_methods) if abstract_methods else set()
        self.is_abstract: bool = is_abstract

    @property
    def arity(self) -> int:
        ctor = self.find_constructor()
        if ctor is None:
            return 0
        if isinstance(ctor, SikharFunction):
            return ctor.arity
        return max(0, ctor.arity - 1)

    @property
    def min_arity(self) -> int:
        ctor = self.find_constructor()
        if ctor is None:
            return 0
        if isinstance(ctor, SikharFunction):
            return ctor.min_arity
        return max(0, ctor.min_arity - 1)

    def find_constructor(self) -> Optional[SikharCallable]:
        if self.constructor is not None:
            return self.constructor
        if self.superclass is not None:
            return self.superclass.find_constructor()
        return None

    def find_method(self, name: str) -> Optional[SikharCallable]:
        if name in self.methods:
            return self.methods[name]
        if self.superclass is not None:
            return self.superclass.find_method(name)
        return None

    def is_private_member(self, name: str) -> bool:
        if name in self.private_members:
            return True
        if self.superclass is not None:
            return self.superclass.is_private_member(name)
        return False

    def collect_default_fields(self) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        if self.superclass is not None:
            fields.update(self.superclass.collect_default_fields())
        fields.update(self.default_fields)
        return fields

    def get_member(self, prop: str, line: int = 1, col: int = 1, filename: str = "<stdin>") -> Any:
        if prop in self.static_members:
            return self.static_members[prop]
        if self.superclass is not None and prop in self.superclass.static_members:
            return self.superclass.static_members[prop]
        from ..errors.error_types import SikharNameError
        raise SikharNameError(
            f"Class '{self.name}' has no static member named '{prop}'",
            filename=filename,
            line=line,
            column=col,
        )

    def set_member(self, prop: str, value: Any) -> None:
        self.static_members[prop] = value

    def call(self, interpreter_or_vm: Any, arguments: List[Any], line: int = 1, column: int = 1) -> Any:
        if self.is_abstract:
            from ..errors.error_types import SikharRuntimeError
            raise SikharRuntimeError(
                f"Cannot instantiate abstract class '{self.name}' declared with 'adhuro'",
                filename=getattr(interpreter_or_vm, "filename", "<stdin>"),
                line=line,
                column=column,
            )
        instance = SikharInstance(self)
        for k, v in self.collect_default_fields().items():
            instance.fields[k] = v
        ctor = self.find_constructor()
        if ctor is not None:
            bound = SikharBoundMethod(instance, ctor)
            bound.call(interpreter_or_vm, arguments, line=line, column=column)
        elif arguments:
            from ..errors.error_types import SikharTypeError
            raise SikharTypeError(
                f"Class '{self.name}' expects 0 constructor arguments, got {len(arguments)}",
                filename=getattr(interpreter_or_vm, "filename", "<stdin>"),
                line=line,
                column=column,
            )
        return instance

    def __repr__(self) -> str:
        return f"<kaksha {self.name}>"


class SikharInstance:
    """An instance of a SikharClass."""
    def __init__(self, klass: SikharClass):
        self.klass = klass
        self.fields: dict[str, Any] = {}

    def get_member(self, prop: str, line: int = 1, col: int = 1, filename: str = "<stdin>", allow_private: bool = False) -> Any:
        if not allow_private and self.klass.is_private_member(prop):
            from ..errors.error_types import SikharRuntimeError
            raise SikharRuntimeError(
                f"Cannot access private ('gupta') member '{prop}' of '{self.klass.name}'",
                filename=filename,
                line=line,
                column=col,
            )
        if prop in self.fields:
            return self.fields[prop]
        method = self.klass.find_method(prop)
        if method is not None:
            return SikharBoundMethod(self, method)
        from ..errors.error_types import SikharNameError
        raise SikharNameError(
            f"Instance of '{self.klass.name}' has no field or method named '{prop}'",
            filename=filename,
            line=line,
            column=col,
        )

    def set_member(self, prop: str, value: Any, line: int = 1, col: int = 1, filename: str = "<stdin>", allow_private: bool = False) -> None:
        if not allow_private and self.klass.is_private_member(prop):
            from ..errors.error_types import SikharRuntimeError
            raise SikharRuntimeError(
                f"Cannot modify private ('gupta') member '{prop}' of '{self.klass.name}'",
                filename=filename,
                line=line,
                column=col,
            )
        self.fields[prop] = value

    def __repr__(self) -> str:
        return f"<{self.klass.name} bastu>"


def is_truthy(val: Any) -> bool:
    """Determine truthiness in Sikhar."""
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return len(val) > 0
    if isinstance(val, (list, dict)):
        return len(val) > 0
    return True


def sikhar_stringify(val: Any, in_collection: bool = False) -> str:
    """Format any Sikhar value for display."""
    if val is None:
        return "khali"
    if isinstance(val, bool):
        return "sacho" if val else "jutho"
    if isinstance(val, float):
        # Clean display for integer floats e.g. 5.0 -> 5.0, 99.5
        s = str(val)
        return s
    if isinstance(val, int):
        return str(val)
    if isinstance(val, str):
        if in_collection:
            return f'"{val}"'
        return val
    if isinstance(val, list):
        items = [sikhar_stringify(item, in_collection=True) for item in val]
        return "[" + ", ".join(items) + "]"
    if isinstance(val, dict):
        pairs = [f'{sikhar_stringify(k, in_collection=True)}: {sikhar_stringify(v, in_collection=True)}' for k, v in val.items()]
        return "{" + ", ".join(pairs) + "}"
    if isinstance(val, (SikharCallable, SikharModule, SikharInstance)):
        return repr(val)
    return str(val)
