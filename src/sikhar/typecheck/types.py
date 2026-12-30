"""
Sikhar Static Type Definitions
Canonical primitive and composite types matching docs/types.md.
"""

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class SikharType:
    name: str
    arity: Optional[int] = None  # For known 'kaam' function signatures

    def __str__(self) -> str:
        return self.name


ANY = SikharType("any")
NUMBER = SikharType("number")
DECIMAL = SikharType("decimal")
TEXT = SikharType("text")
BOOLEAN = SikharType("boolean")
NULL = SikharType("null")
LIST = SikharType("list")
MAP = SikharType("map")
KAAM = SikharType("kaam")


TYPE_ALIASES: Dict[str, SikharType] = {
    "any": ANY,
    "sabai": ANY,
    "number": NUMBER,
    "int": NUMBER,
    "sankhya": NUMBER,
    "ank": NUMBER,
    "decimal": DECIMAL,
    "float": DECIMAL,
    "dashamlav": DECIMAL,
    "text": TEXT,
    "string": TEXT,
    "str": TEXT,
    "paath": TEXT,
    "shabda": TEXT,
    "boolean": BOOLEAN,
    "bool": BOOLEAN,
    "satya": BOOLEAN,
    "null": NULL,
    "khali": NULL,
    "list": LIST,
    "suchi": LIST,
    "map": MAP,
    "naksa": MAP,
    "kaam": KAAM,
    "function": KAAM,
}


def resolve_type_name(name: str) -> Optional[SikharType]:
    """Resolve a type annotation name to a canonical SikharType, or None if unknown."""
    return TYPE_ALIASES.get(name.strip())


def is_numeric(t: SikharType) -> bool:
    return t.name in ("number", "decimal")


def is_assignable(expected: SikharType, actual: SikharType) -> bool:
    """
    Check whether a value of type `actual` can be assigned to a slot of type `expected`.
    Uses gradual typing rules: `any` is compatible with every type, and `number` widens
    safely to `decimal`.
    """
    if expected.name == "any" or actual.name == "any":
        return True
    if expected.name == actual.name:
        return True
    if expected.name == "decimal" and actual.name == "number":
        return True
    return False
