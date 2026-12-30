"""
Sikhar Static Type Checker
Performs gradual static type checking over Sikhar ASTs:
- Validates declared type annotations (`rakha x: number = ...`, `sthayi PI: decimal = ...`)
- Enforces declared variable types on `badla` reassignments
- Statically rejects mutations of `sthayi` constants
- Checks numeric/unary operator compatibility on statically known types
- Checks callability and arity for known `kaam` functions
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..errors.error_types import SikharTypeError
from ..parser.ast_nodes import (
    AssertStatement,
    Assignment,
    BinaryExpression,
    Block,
    BreakStatement,
    ClassDeclaration,
    ConstantDeclaration,
    ContinueStatement,
    DekhaStatement,
    ExportStatement,
    Expression,
    ExpressionStatement,
    ForStatement,
    FunctionCall,
    FunctionDeclaration,
    FunctionExpression,
    Identifier,
    IfStatement,
    ImportExpression,
    IndexExpression,
    InterfaceDeclaration,
    ListLiteral,
    Literal,
    MapLiteral,
    MatchStatement,
    MemberExpression,
    Program,
    ReturnStatement,
    Statement,
    SuperExpression,
    ThisExpression,
    ThrowStatement,
    TryStatement,
    UnaryExpression,
    VariableDeclaration,
    WhileStatement,
)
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
    is_numeric,
    resolve_type_name,
)


@dataclass
class SymbolInfo:
    declared_type: SikharType  # Enforced type (ANY if unannotated)
    inferred_type: SikharType  # Best-effort inferred type for diagnostics
    is_const: bool = False
    is_annotated: bool = False


class TypeEnv:
    def __init__(self, parent: Optional["TypeEnv"] = None):
        self.parent: Optional[TypeEnv] = parent
        self.symbols: Dict[str, SymbolInfo] = {}

    def define(
        self,
        name: str,
        declared_type: SikharType,
        inferred_type: Optional[SikharType] = None,
        is_const: bool = False,
        is_annotated: bool = False,
    ) -> None:
        self.symbols[name] = SymbolInfo(
            declared_type=declared_type,
            inferred_type=inferred_type if inferred_type is not None else declared_type,
            is_const=is_const,
            is_annotated=is_annotated,
        )

    def lookup(self, name: str) -> Optional[SymbolInfo]:
        if name in self.symbols:
            return self.symbols[name]
        if self.parent is not None:
            return self.parent.lookup(name)
        return None


class TypeChecker:
    """Gradual static type checker for Sikhar programs."""

    def __init__(self, source: str = "", filename: str = "<stdin>"):
        self.source: str = source
        self.filename: str = filename
        self.errors: List[SikharTypeError] = []
        self.env: TypeEnv = TypeEnv()

    def _get_source_line(self, line_no: int) -> Optional[str]:
        if not self.source:
            return None
        lines = self.source.splitlines()
        if 1 <= line_no <= len(lines):
            return lines[line_no - 1]
        return None

    def _error(self, message: str, line: int, column: int) -> None:
        self.errors.append(
            SikharTypeError(
                message,
                filename=self.filename,
                line=line,
                column=column,
                source_line=self._get_source_line(line),
            )
        )

    def check(self, program: Program) -> List[SikharTypeError]:
        self.errors = []
        for stmt in program.statements:
            self._check_statement(stmt)
        return self.errors

    def _push_scope(self) -> None:
        self.env = TypeEnv(parent=self.env)

    def _pop_scope(self) -> None:
        if self.env.parent is not None:
            self.env = self.env.parent

    # ==========================================
    # Statements
    # ==========================================

    def _check_statement(self, stmt: Statement) -> None:
        if isinstance(stmt, VariableDeclaration):
            self._check_var_decl(stmt)
        elif isinstance(stmt, ConstantDeclaration):
            self._check_const_decl(stmt)
        elif isinstance(stmt, Assignment):
            self._check_assignment(stmt)
        elif isinstance(stmt, DekhaStatement):
            self._infer_expression(stmt.expression)
        elif isinstance(stmt, IfStatement):
            self._infer_expression(stmt.condition)
            self._check_block(stmt.then_branch)
            for elif_cond, elif_body in stmt.elif_branches:
                self._infer_expression(elif_cond)
                self._check_block(elif_body)
            if stmt.else_branch is not None:
                self._check_block(stmt.else_branch)
        elif isinstance(stmt, WhileStatement):
            self._infer_expression(stmt.condition)
            self._check_block(stmt.body)
        elif isinstance(stmt, ForStatement):
            self._infer_expression(stmt.iterable)
            self._push_scope()
            self.env.define(stmt.var_name, ANY, ANY)
            for s in stmt.body.statements:
                self._check_statement(s)
            self._pop_scope()
        elif isinstance(stmt, FunctionDeclaration):
            fn_type = SikharType("kaam", arity=len(stmt.parameters))
            self.env.define(stmt.name, fn_type, fn_type, is_const=False, is_annotated=True)
            self._push_scope()
            for param in stmt.parameters:
                self.env.define(param, ANY, ANY)
            for s in stmt.body.statements:
                self._check_statement(s)
            self._pop_scope()
        elif isinstance(stmt, InterfaceDeclaration):
            self.env.define(stmt.name, ANY, ANY, is_const=True)
        elif isinstance(stmt, ClassDeclaration):
            ctor_arity = len(stmt.constructor.parameters) if stmt.constructor is not None else 0
            cls_type = SikharType("kaam", arity=ctor_arity)
            self.env.define(stmt.name, cls_type, cls_type, is_const=False, is_annotated=True)
            for prop in stmt.properties:
                if prop.default_value is not None:
                    self._infer_expression(prop.default_value)
            if stmt.constructor is not None:
                self._push_scope()
                self.env.define("yo", ANY, ANY, is_const=True)
                if stmt.superclass is not None:
                    self.env.define("parent", ANY, ANY, is_const=True)
                for param in stmt.constructor.parameters:
                    self.env.define(param, ANY, ANY)
                for s in stmt.constructor.body.statements:
                    self._check_statement(s)
                self._pop_scope()
            if stmt.method_meta:
                for meta in stmt.method_meta:
                    if meta.is_abstract:
                        continue
                    self._push_scope()
                    if not meta.is_static:
                        self.env.define("yo", ANY, ANY, is_const=True)
                    if stmt.superclass is not None:
                        self.env.define("parent", ANY, ANY, is_const=True)
                    for param in meta.func.parameters:
                        self.env.define(param, ANY, ANY)
                    for s in meta.func.body.statements:
                        self._check_statement(s)
                    self._pop_scope()
            else:
                for method in stmt.methods:
                    self._push_scope()
                    self.env.define("yo", ANY, ANY, is_const=True)
                    if stmt.superclass is not None:
                        self.env.define("parent", ANY, ANY, is_const=True)
                    for param in method.parameters:
                        self.env.define(param, ANY, ANY)
                    for s in method.body.statements:
                        self._check_statement(s)
                    self._pop_scope()
        elif isinstance(stmt, ReturnStatement):
            if stmt.value is not None:
                self._infer_expression(stmt.value)
        elif isinstance(stmt, TryStatement):
            self._check_block(stmt.try_block)
            if stmt.catch_block is not None:
                self._push_scope()
                if stmt.catch_var:
                    self.env.define(stmt.catch_var, ANY, ANY)
                for s in stmt.catch_block.statements:
                    self._check_statement(s)
                self._pop_scope()
            if stmt.finally_block is not None:
                self._check_block(stmt.finally_block)
        elif isinstance(stmt, MatchStatement):
            self._infer_expression(stmt.subject)
            for arm in stmt.arms:
                if arm.pattern is not None:
                    self._infer_expression(arm.pattern)
                self._check_block(arm.body)
        elif isinstance(stmt, ThrowStatement):
            self._infer_expression(stmt.expression)
        elif isinstance(stmt, AssertStatement):
            self._infer_expression(stmt.condition)
            if stmt.message is not None:
                self._infer_expression(stmt.message)
        elif isinstance(stmt, ExportStatement):
            if stmt.declaration is not None:
                self._check_statement(stmt.declaration)
        elif isinstance(stmt, ExpressionStatement):
            if isinstance(stmt.expression, ImportExpression):
                from pathlib import Path
                mod_path = stmt.expression.module_path
                clean_name = Path(mod_path).stem if mod_path.endswith(".sk") else mod_path.split(".")[-1]
                self.env.define(clean_name, ANY, ANY)
            else:
                self._infer_expression(stmt.expression)
        elif isinstance(stmt, Block):
            self._check_block(stmt)
        elif isinstance(stmt, (BreakStatement, ContinueStatement)):
            return

    def _check_block(self, block: Block) -> None:
        self._push_scope()
        for s in block.statements:
            self._check_statement(s)
        self._pop_scope()

    def _resolve_annotation(self, name: str, line: int, column: int) -> SikharType:
        resolved = resolve_type_name(name)
        if resolved is None:
            self._error(f"Unknown type annotation '{name}'", line, column)
            return ANY
        return resolved

    def _check_var_decl(self, stmt: VariableDeclaration) -> None:
        init_type = self._infer_expression(stmt.initializer) if stmt.initializer is not None else NULL

        if stmt.type_annotation is not None:
            declared = self._resolve_annotation(stmt.type_annotation, stmt.line, stmt.column)
            if stmt.initializer is not None and not is_assignable(declared, init_type):
                self._error(
                    f"Type mismatch: cannot assign '{init_type}' to variable '{stmt.name}' of type '{declared}'",
                    stmt.line,
                    stmt.column,
                )
            self.env.define(stmt.name, declared, init_type if init_type.name != "any" else declared, is_const=False, is_annotated=True)
        else:
            self.env.define(stmt.name, ANY, init_type, is_const=False, is_annotated=False)

    def _check_const_decl(self, stmt: ConstantDeclaration) -> None:
        init_type = self._infer_expression(stmt.initializer)

        if stmt.type_annotation is not None:
            declared = self._resolve_annotation(stmt.type_annotation, stmt.line, stmt.column)
            if not is_assignable(declared, init_type):
                self._error(
                    f"Type mismatch: cannot assign '{init_type}' to constant '{stmt.name}' of type '{declared}'",
                    stmt.line,
                    stmt.column,
                )
            self.env.define(stmt.name, declared, declared, is_const=True, is_annotated=True)
        else:
            self.env.define(stmt.name, init_type, init_type, is_const=True, is_annotated=False)

    def _check_assignment(self, stmt: Assignment) -> None:
        val_type = self._infer_expression(stmt.value)

        if isinstance(stmt.target, Identifier):
            sym = self.env.lookup(stmt.target.name)
            if sym is not None:
                if sym.is_const:
                    self._error(
                        f"Cannot modify constant '{stmt.target.name}' declared with 'sthayi'",
                        stmt.line,
                        stmt.column,
                    )
                    return
                if sym.is_annotated and not is_assignable(sym.declared_type, val_type):
                    self._error(
                        f"Type mismatch: cannot assign '{val_type}' to variable '{stmt.target.name}' of type '{sym.declared_type}'",
                        stmt.line,
                        stmt.column,
                    )
        else:
            self._infer_expression(stmt.target)

    # ==========================================
    # Expressions
    # ==========================================

    def _infer_expression(self, expr: Expression) -> SikharType:
        if isinstance(expr, Literal):
            lt = getattr(expr, "literal_type", "null")
            if lt == "number":
                return NUMBER
            if lt == "decimal":
                return DECIMAL
            if lt in ("text", "raw_text"):
                return TEXT
            if lt == "boolean":
                return BOOLEAN
            if lt == "null":
                return NULL
            return ANY

        if isinstance(expr, Identifier):
            sym = self.env.lookup(expr.name)
            if sym is None:
                return ANY
            return sym.declared_type if sym.is_annotated else sym.inferred_type

        if isinstance(expr, ListLiteral):
            for el in expr.elements:
                self._infer_expression(el)
            return LIST

        if isinstance(expr, MapLiteral):
            for k, v in expr.entries:
                self._infer_expression(k)
                self._infer_expression(v)
            return MAP

        if isinstance(expr, FunctionExpression):
            self._push_scope()
            for param in expr.parameters:
                self.env.define(param, ANY, ANY)
            for s in expr.body.statements:
                self._check_statement(s)
            self._pop_scope()
            return SikharType("kaam", arity=len(expr.parameters))

        if isinstance(expr, UnaryExpression):
            operand_type = self._infer_expression(expr.operand)
            if expr.operator == "-":
                if operand_type.name != "any" and not is_numeric(operand_type):
                    self._error(
                        f"Unary '-' requires 'number' or 'decimal', got '{operand_type}'",
                        expr.line,
                        expr.column,
                    )
                    return ANY
                return operand_type
            if expr.operator in ("!", "chaina", "not", "hoina"):
                return BOOLEAN
            return ANY

        if isinstance(expr, BinaryExpression):
            left_t = self._infer_expression(expr.left)
            right_t = self._infer_expression(expr.right)
            op = expr.operator

            if op in ("-", "*", "/", "%"):
                if left_t.name != "any" and not is_numeric(left_t):
                    self._error(
                        f"Operator '{op}' requires numeric operands, got '{left_t}' and '{right_t}'",
                        expr.line,
                        expr.column,
                    )
                    return ANY
                if right_t.name != "any" and not is_numeric(right_t):
                    self._error(
                        f"Operator '{op}' requires numeric operands, got '{left_t}' and '{right_t}'",
                        expr.line,
                        expr.column,
                    )
                    return ANY
                if left_t.name == "decimal" or right_t.name == "decimal" or op == "/":
                    return DECIMAL if (op == "/" and left_t.name != "any") else (DECIMAL if "decimal" in (left_t.name, right_t.name) else ANY)
                if left_t.name == "number" and right_t.name == "number":
                    return NUMBER
                return ANY

            if op == "+":
                if left_t.name == "text" or right_t.name == "text":
                    return TEXT
                if left_t.name == "list" and right_t.name == "list":
                    return LIST
                if left_t.name == "number" and right_t.name == "number":
                    return NUMBER
                if is_numeric(left_t) and is_numeric(right_t):
                    return DECIMAL
                return ANY

            if op in ("==", "!="):
                return BOOLEAN

            if op in ("<", "<=", ">", ">="):
                if (
                    left_t.name != "any"
                    and right_t.name != "any"
                    and not (is_numeric(left_t) and is_numeric(right_t))
                    and left_t.name != right_t.name
                ):
                    self._error(
                        f"Cannot compare incompatible types '{left_t}' and '{right_t}' with '{op}'",
                        expr.line,
                        expr.column,
                    )
                return BOOLEAN

            if op in ("ra", "wa", "and", "or"):
                return ANY

            return ANY

        if isinstance(expr, FunctionCall):
            callee_type = self._infer_expression(expr.callee)
            for arg in expr.arguments:
                self._infer_expression(arg)

            if callee_type.name != "any" and callee_type.name != "kaam":
                self._error(
                    f"Type '{callee_type}' is not callable",
                    expr.line,
                    expr.column,
                )
            elif callee_type.name == "kaam" and callee_type.arity is not None:
                if len(expr.arguments) != callee_type.arity:
                    name = expr.callee.name if isinstance(expr.callee, Identifier) else "<function>"
                    self._error(
                        f"Function '{name}' expects {callee_type.arity} arguments, got {len(expr.arguments)}",
                        expr.line,
                        expr.column,
                    )
            return ANY

        if isinstance(expr, IndexExpression):
            self._infer_expression(expr.target)
            self._infer_expression(expr.index)
            return ANY

        if isinstance(expr, MemberExpression):
            self._infer_expression(expr.target)
            return ANY

        if isinstance(expr, ThisExpression):
            if self.env.lookup("yo") is None:
                self._error(
                    "Cannot use 'yo' outside of a 'varg' method or 'nirmaan'",
                    expr.line,
                    expr.column,
                )
            return ANY

        if isinstance(expr, SuperExpression):
            if self.env.lookup("parent") is None:
                self._error(
                    "Cannot use 'parent' outside of a 'kaksha' with 'sarne'",
                    expr.line,
                    expr.column,
                )
            return ANY

        if isinstance(expr, ImportExpression):
            return ANY

        return ANY


def check_program(program: Program, source: str = "", filename: str = "<stdin>") -> List[SikharTypeError]:
    """Convenience helper to run static type checking on a parsed Program."""
    return TypeChecker(source=source, filename=filename).check(program)
