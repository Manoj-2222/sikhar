"""
Sikhar Static Type Checker Package
Gradual, non-breaking static type checking for Sikhar (.sk).
"""

from .types import (
    ANY,
    BOOLEAN,
    DECIMAL,
    KAAM,
    LIST,
    MAP,
    NULL,
    NUMBER,
    TEXT,
    SikharType,
    is_assignable,
    resolve_type_name,
)
from .checker import TypeChecker, check_program

__all__ = [
    "ANY",
    "BOOLEAN",
    "DECIMAL",
    "KAAM",
    "LIST",
    "MAP",
    "NULL",
    "NUMBER",
    "TEXT",
    "SikharType",
    "TypeChecker",
    "check_program",
    "is_assignable",
    "resolve_type_name",
]
