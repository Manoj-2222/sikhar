"""
Sikhar AST → WebAssembly (.wasm) Compiler.
Emits standalone W3C WebAssembly binaries directly from Sikhar (.sk) ASTs
with zero external compiler toolchains (no gcc/clang/rustc).

Representation:
- Numeric values (number, decimal, boolean as 1.0/0.0, null/khali as 0.0) are unboxed `f64`.
- Strings live in Linear Memory static data section; passed as (ptr: i32, len: i32) to `env.dekha_str`.
- Lists live in Linear Memory allocated via bump pointer `global 0` (`heap_ptr`):
  header `[len: i32, pad: 4 bytes]` followed by `len` elements of `f64` (8 bytes each).
- Imports `env.dekha(f64)` (func 0) and `env.dekha_str(i32, i32)` (func 1).
- Exports `memory` (1+ page of Linear Memory), every top-level `kaam`, and `main() -> f64`.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..errors.error_types import SikharCompileError
from ..parser.ast_nodes import (
    Assignment,
    BinaryExpression,
    Block,
    BreakStatement,
    ConstantDeclaration,
    ContinueStatement,
    DekhaStatement,
    Expression,
    ExpressionStatement,
    ForStatement,
    FunctionCall,
    FunctionDeclaration,
    Identifier,
    IfStatement,
    IndexExpression,
    ListLiteral,
    Literal,
    Program,
    ReturnStatement,
    Statement,
    UnaryExpression,
    VariableDeclaration,
    WhileStatement,
)
from .encoder import (
    BLOCK_VOID,
    KIND_FUNC,
    KIND_MEMORY,
    OP_BLOCK,
    OP_BR,
    OP_BR_IF,
    OP_CALL,
    OP_DROP,
    OP_ELSE,
    OP_END,
    OP_F64_ADD,
    OP_F64_CONST,
    OP_F64_CONVERT_I32_S,
    OP_F64_CONVERT_I32_U,
    OP_F64_DIV,
    OP_F64_EQ,
    OP_F64_GE,
    OP_F64_GT,
    OP_F64_LE,
    OP_F64_LOAD,
    OP_F64_LT,
    OP_F64_MUL,
    OP_F64_NE,
    OP_F64_NEG,
    OP_F64_STORE,
    OP_F64_SUB,
    OP_GLOBAL_GET,
    OP_GLOBAL_SET,
    OP_I32_ADD,
    OP_I32_CONST,
    OP_I32_EQZ,
    OP_I32_LOAD,
    OP_I32_MUL,
    OP_I32_REM_S,
    OP_I32_STORE,
    OP_I32_TRUNC_F64_S,
    OP_I32_TRUNC_F64_U,
    OP_IF,
    OP_LOCAL_GET,
    OP_LOCAL_SET,
    OP_LOOP,
    OP_RETURN,
    SEC_CODE,
    SEC_DATA,
    SEC_EXPORT,
    SEC_FUNCTION,
    SEC_GLOBAL,
    SEC_IMPORT,
    SEC_MEMORY,
    SEC_TYPE,
    VAL_F64,
    VAL_I32,
    WASM_MAGIC,
    WASM_VERSION,
    encode_f64,
    encode_func_type,
    encode_section,
    encode_sleb128,
    encode_str,
    encode_uleb128,
    encode_vec,
)


@dataclass
class _FuncInfo:
    name: str
    index: int
    arity: int
    type_index: int
    params: List[str] = field(default_factory=list)
    body_stmts: List[Statement] = field(default_factory=list)


class _FuncBuilder:
    def __init__(self, compiler: "WasmCompiler", name: str, params: List[str]):
        self.compiler = compiler
        self.name = name
        self.code = bytearray()
        self.locals: Dict[str, int] = {}
        self.local_types: Dict[int, int] = {}
        self.const_locals: set[str] = set()
        self.str_vars: Dict[str, Tuple[int, int]] = {}  # var_name -> (ptr, len)
        self.param_count = len(params)
        self.next_local_idx = 0

        for p in params:
            self.locals[p] = self.next_local_idx
            self.local_types[self.next_local_idx] = VAL_F64
            self.next_local_idx += 1

        self.control_depth: int = 0
        self.loops: List[Tuple[int, int]] = []
        self._tmp_counter: int = 0

    def emit(self, byte_val: int) -> None:
        self.code.append(byte_val & 0xFF)

    def emit_bytes(self, data: bytes) -> None:
        self.code.extend(data)

    def emit_i32_const(self, val: int) -> None:
        self.emit(OP_I32_CONST)
        self.emit_bytes(encode_sleb128(val))

    def emit_f64_const(self, val: float) -> None:
        self.emit(OP_F64_CONST)
        self.emit_bytes(encode_f64(val))

    def declare_local(self, name: str, is_const: bool = False, val_type: int = VAL_F64) -> int:
        if name in self.locals:
            return self.locals[name]
        idx = self.next_local_idx
        self.locals[name] = idx
        self.local_types[idx] = val_type
        self.next_local_idx += 1
        if is_const:
            self.const_locals.add(name)
        return idx

    def _new_temp(self, prefix: str, val_type: int = VAL_F64) -> int:
        self._tmp_counter += 1
        return self.declare_local(f"({prefix}_{self._tmp_counter})", val_type=val_type)

    def emit_bool_to_f64(self) -> None:
        self.emit(OP_F64_CONVERT_I32_S)

    def emit_f64_to_i32_bool(self) -> None:
        self.emit_f64_const(0.0)
        self.emit(OP_F64_NE)

    def emit_stmts(self, stmts: List[Statement]) -> None:
        for stmt in stmts:
            self.emit_stmt(stmt)

    def emit_stmt(self, stmt: Statement) -> None:
        if isinstance(stmt, VariableDeclaration):
            if isinstance(stmt.initializer, Literal) and isinstance(stmt.initializer.value, str):
                ptr, length = self.compiler.intern_string(stmt.initializer.value)
                self.str_vars[stmt.name] = (ptr, length)
                slot = self.declare_local(stmt.name, is_const=False)
                self.emit_f64_const(float(ptr))
                self.emit(OP_LOCAL_SET)
                self.emit_bytes(encode_uleb128(slot))
                return

            self.str_vars.pop(stmt.name, None)
            slot = self.declare_local(stmt.name, is_const=False)
            if stmt.initializer is not None:
                self.emit_expr(stmt.initializer)
            else:
                self.emit_f64_const(0.0)
            self.emit(OP_LOCAL_SET)
            self.emit_bytes(encode_uleb128(slot))

        elif isinstance(stmt, ConstantDeclaration):
            if isinstance(stmt.initializer, Literal) and isinstance(stmt.initializer.value, str):
                ptr, length = self.compiler.intern_string(stmt.initializer.value)
                self.str_vars[stmt.name] = (ptr, length)
                slot = self.declare_local(stmt.name, is_const=True)
                self.emit_f64_const(float(ptr))
                self.emit(OP_LOCAL_SET)
                self.emit_bytes(encode_uleb128(slot))
                return

            slot = self.declare_local(stmt.name, is_const=True)
            self.emit_expr(stmt.initializer)
            self.emit(OP_LOCAL_SET)
            self.emit_bytes(encode_uleb128(slot))

        elif isinstance(stmt, Assignment):
            if isinstance(stmt.target, IndexExpression):
                # Memory store: arr[idx] = val
                self._emit_list_addr(stmt.target.target, stmt.target.index)
                self.emit_expr(stmt.value)
                self.emit(OP_F64_STORE)
                self.emit(0x03)  # align 8 bytes
                self.emit_bytes(encode_uleb128(0))
                return

            if not isinstance(stmt.target, Identifier):
                raise SikharCompileError(
                    "WASM backend supports variable and list-index assignments",
                    filename=self.compiler.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            name = stmt.target.name
            if name not in self.locals:
                raise SikharCompileError(
                    f"Undefined variable '{name}' in WASM compilation",
                    filename=self.compiler.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            if name in self.const_locals:
                raise SikharCompileError(
                    f"Cannot modify constant '{name}' declared with 'sthayi'",
                    filename=self.compiler.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            if isinstance(stmt.value, Literal) and isinstance(stmt.value.value, str):
                ptr, length = self.compiler.intern_string(stmt.value.value)
                self.str_vars[name] = (ptr, length)
                self.emit_f64_const(float(ptr))
            else:
                self.str_vars.pop(name, None)
                self.emit_expr(stmt.value)
            self.emit(OP_LOCAL_SET)
            self.emit_bytes(encode_uleb128(self.locals[name]))

        elif isinstance(stmt, DekhaStatement):
            if isinstance(stmt.expression, Literal) and isinstance(stmt.expression.value, str):
                ptr, length = self.compiler.intern_string(stmt.expression.value)
                self.emit_i32_const(ptr)
                self.emit_i32_const(length)
                self.emit(OP_CALL)
                self.emit_bytes(encode_uleb128(self.compiler.dekha_str_import_index))
                return
            if isinstance(stmt.expression, Identifier) and stmt.expression.name in self.str_vars:
                ptr, length = self.str_vars[stmt.expression.name]
                self.emit_i32_const(ptr)
                self.emit_i32_const(length)
                self.emit(OP_CALL)
                self.emit_bytes(encode_uleb128(self.compiler.dekha_str_import_index))
                return

            self.emit_expr(stmt.expression)
            self.emit(OP_CALL)
            self.emit_bytes(encode_uleb128(self.compiler.dekha_import_index))

        elif isinstance(stmt, ReturnStatement):
            if stmt.value is not None:
                self.emit_expr(stmt.value)
            else:
                self.emit_f64_const(0.0)
            self.emit(OP_RETURN)

        elif isinstance(stmt, IfStatement):
            self._emit_if(stmt)

        elif isinstance(stmt, WhileStatement):
            self._emit_while(stmt)

        elif isinstance(stmt, ForStatement):
            self._emit_for(stmt)

        elif isinstance(stmt, BreakStatement):
            if not self.loops:
                raise SikharCompileError(
                    "Cannot use 'rok' (break) outside a loop",
                    filename=self.compiler.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            break_depth, _ = self.loops[-1]
            self.emit(OP_BR)
            self.emit_bytes(encode_uleb128(self.control_depth - break_depth))

        elif isinstance(stmt, ContinueStatement):
            if not self.loops:
                raise SikharCompileError(
                    "Cannot use 'jaari' (continue) outside a loop",
                    filename=self.compiler.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            _, continue_depth = self.loops[-1]
            self.emit(OP_BR)
            self.emit_bytes(encode_uleb128(self.control_depth - continue_depth))

        elif isinstance(stmt, Block):
            self.emit_stmts(stmt.statements)

        elif isinstance(stmt, ExpressionStatement):
            self.emit_expr(stmt.expression)
            self.emit(OP_DROP)

        else:
            raise SikharCompileError(
                f"Statement '{type(stmt).__name__}' is not yet supported in the WASM backend",
                filename=self.compiler.filename,
                line=stmt.line,
                column=stmt.column,
            )

    def _emit_if(self, stmt: IfStatement) -> None:
        self.emit_expr(stmt.condition)
        self.emit_f64_to_i32_bool()
        self.emit(OP_IF)
        self.emit(BLOCK_VOID)
        self.control_depth += 1

        self.emit_stmts(stmt.then_branch.statements)

        if stmt.elif_branches or stmt.else_branch is not None:
            self.emit(OP_ELSE)
            open_ifs = 1
            for elif_cond, elif_body in stmt.elif_branches:
                self.emit_expr(elif_cond)
                self.emit_f64_to_i32_bool()
                self.emit(OP_IF)
                self.emit(BLOCK_VOID)
                self.control_depth += 1
                open_ifs += 1
                self.emit_stmts(elif_body.statements)
                self.emit(OP_ELSE)
            if stmt.else_branch is not None:
                self.emit_stmts(stmt.else_branch.statements)
            for _ in range(open_ifs):
                self.emit(OP_END)
                self.control_depth -= 1
        else:
            self.emit(OP_END)
            self.control_depth -= 1

    def _emit_while(self, stmt: WhileStatement) -> None:
        self.emit(OP_BLOCK)
        self.emit(BLOCK_VOID)
        self.control_depth += 1
        break_depth = self.control_depth

        self.emit(OP_LOOP)
        self.emit(BLOCK_VOID)
        self.control_depth += 1
        continue_depth = self.control_depth

        self.loops.append((break_depth, continue_depth))

        self.emit_expr(stmt.condition)
        self.emit_f64_to_i32_bool()
        self.emit(OP_I32_EQZ)
        self.emit(OP_BR_IF)
        self.emit_bytes(encode_uleb128(1))

        self.emit_stmts(stmt.body.statements)

        self.emit(OP_BR)
        self.emit_bytes(encode_uleb128(0))

        self.loops.pop()
        self.emit(OP_END)
        self.control_depth -= 1
        self.emit(OP_END)
        self.control_depth -= 1

    def _emit_for(self, stmt: ForStatement) -> None:
        # Evaluate list pointer into hidden i32 local
        list_ptr_local = self._new_temp("for_ptr", VAL_I32)
        len_local = self._new_temp("for_len", VAL_I32)
        idx_local = self._new_temp("for_idx", VAL_I32)
        var_slot = self.declare_local(stmt.var_name, is_const=False)

        self.emit_expr(stmt.iterable)
        self.emit(OP_I32_TRUNC_F64_U)
        self.emit(OP_LOCAL_SET)
        self.emit_bytes(encode_uleb128(list_ptr_local))

        # len = i32.load(list_ptr)
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(list_ptr_local))
        self.emit(OP_I32_LOAD)
        self.emit(0x02)  # align 4 bytes
        self.emit_bytes(encode_uleb128(0))
        self.emit(OP_LOCAL_SET)
        self.emit_bytes(encode_uleb128(len_local))

        # idx = -1 (pre-incremented at loop header so `jaari` advances cleanly)
        self.emit_i32_const(-1)
        self.emit(OP_LOCAL_SET)
        self.emit_bytes(encode_uleb128(idx_local))

        self.emit(OP_BLOCK)
        self.emit(BLOCK_VOID)
        self.control_depth += 1
        break_depth = self.control_depth

        self.emit(OP_LOOP)
        self.emit(BLOCK_VOID)
        self.control_depth += 1
        continue_depth = self.control_depth

        self.loops.append((break_depth, continue_depth))

        # idx = idx + 1
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(idx_local))
        self.emit_i32_const(1)
        self.emit(OP_I32_ADD)
        self.emit(OP_LOCAL_SET)
        self.emit_bytes(encode_uleb128(idx_local))

        # if idx >= len -> break (exit block)
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(idx_local))
        self.emit(OP_F64_CONVERT_I32_S)
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(len_local))
        self.emit(OP_F64_CONVERT_I32_S)
        self.emit(OP_F64_GE)
        self.emit(OP_BR_IF)
        self.emit_bytes(encode_uleb128(1))

        # var = f64.load(list_ptr + 8 + idx * 8)
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(list_ptr_local))
        self.emit_i32_const(8)
        self.emit(OP_I32_ADD)
        self.emit(OP_LOCAL_GET)
        self.emit_bytes(encode_uleb128(idx_local))
        self.emit_i32_const(8)
        self.emit(OP_I32_MUL)
        self.emit(OP_I32_ADD)
        self.emit(OP_F64_LOAD)
        self.emit(0x03)
        self.emit_bytes(encode_uleb128(0))
        self.emit(OP_LOCAL_SET)
        self.emit_bytes(encode_uleb128(var_slot))

        self.emit_stmts(stmt.body.statements)

        self.emit(OP_BR)
        self.emit_bytes(encode_uleb128(0))

        self.loops.pop()
        self.emit(OP_END)
        self.control_depth -= 1
        self.emit(OP_END)
        self.control_depth -= 1

    def _emit_list_addr(self, target_expr: Expression, index_expr: Expression) -> None:
        self.emit_expr(target_expr)
        self.emit(OP_I32_TRUNC_F64_U)
        self.emit_i32_const(8)
        self.emit(OP_I32_ADD)
        self.emit_expr(index_expr)
        self.emit(OP_I32_TRUNC_F64_S)
        self.emit_i32_const(8)
        self.emit(OP_I32_MUL)
        self.emit(OP_I32_ADD)

    def emit_expr(self, expr: Expression) -> None:
        if isinstance(expr, Literal):
            if expr.value is None:
                self.emit_f64_const(0.0)
            elif isinstance(expr.value, bool):
                self.emit_f64_const(1.0 if expr.value else 0.0)
            elif isinstance(expr.value, (int, float)):
                self.emit_f64_const(float(expr.value))
            elif isinstance(expr.value, str):
                ptr, _ = self.compiler.intern_string(expr.value)
                self.emit_f64_const(float(ptr))
            else:
                raise SikharCompileError(
                    f"Literal type '{type(expr.value).__name__}' is not yet supported in the WASM backend",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )

        elif isinstance(expr, ListLiteral):
            # Bump-allocate header (8 bytes) + len * 8 bytes
            n = len(expr.elements)
            base_local = self._new_temp("list_base", VAL_I32)

            # base = global.heap_ptr
            self.emit(OP_GLOBAL_GET)
            self.emit_bytes(encode_uleb128(0))
            self.emit(OP_LOCAL_SET)
            self.emit_bytes(encode_uleb128(base_local))

            # global.heap_ptr = base + 8 + n * 8
            self.emit(OP_LOCAL_GET)
            self.emit_bytes(encode_uleb128(base_local))
            self.emit_i32_const(8 + n * 8)
            self.emit(OP_I32_ADD)
            self.emit(OP_GLOBAL_SET)
            self.emit_bytes(encode_uleb128(0))

            # Store length at base + 0
            self.emit(OP_LOCAL_GET)
            self.emit_bytes(encode_uleb128(base_local))
            self.emit_i32_const(n)
            self.emit(OP_I32_STORE)
            self.emit(0x02)
            self.emit_bytes(encode_uleb128(0))

            # Store each element at base + 8 + i * 8
            for i, el in enumerate(expr.elements):
                self.emit(OP_LOCAL_GET)
                self.emit_bytes(encode_uleb128(base_local))
                self.emit_i32_const(8 + i * 8)
                self.emit(OP_I32_ADD)
                self.emit_expr(el)
                self.emit(OP_F64_STORE)
                self.emit(0x03)
                self.emit_bytes(encode_uleb128(0))

            # Return list base pointer as f64
            self.emit(OP_LOCAL_GET)
            self.emit_bytes(encode_uleb128(base_local))
            self.emit(OP_F64_CONVERT_I32_U)

        elif isinstance(expr, IndexExpression):
            self._emit_list_addr(expr.target, expr.index)
            self.emit(OP_F64_LOAD)
            self.emit(0x03)
            self.emit_bytes(encode_uleb128(0))

        elif isinstance(expr, Identifier):
            if expr.name not in self.locals:
                raise SikharCompileError(
                    f"Undefined variable '{expr.name}' in WASM compilation",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )
            self.emit(OP_LOCAL_GET)
            self.emit_bytes(encode_uleb128(self.locals[expr.name]))

        elif isinstance(expr, UnaryExpression):
            self.emit_expr(expr.operand)
            if expr.operator == "-":
                self.emit(OP_F64_NEG)
            elif expr.operator in ("!", "not", "hoina", "chaina"):
                self.emit_f64_to_i32_bool()
                self.emit(OP_I32_EQZ)
                self.emit_bool_to_f64()
            else:
                raise SikharCompileError(
                    f"Unsupported unary operator '{expr.operator}' in WASM backend",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )

        elif isinstance(expr, BinaryExpression):
            op = expr.operator
            if op in ("ra", "and"):
                self.emit_expr(expr.left)
                self.emit_f64_to_i32_bool()
                self.emit(OP_IF)
                self.emit(VAL_F64)
                self.control_depth += 1
                self.emit_expr(expr.right)
                self.emit(OP_ELSE)
                self.emit_f64_const(0.0)
                self.emit(OP_END)
                self.control_depth -= 1
                return

            if op in ("wa", "or"):
                self.emit_expr(expr.left)
                self.emit_f64_to_i32_bool()
                self.emit(OP_IF)
                self.emit(VAL_F64)
                self.control_depth += 1
                self.emit_f64_const(1.0)
                self.emit(OP_ELSE)
                self.emit_expr(expr.right)
                self.emit(OP_END)
                self.control_depth -= 1
                return

            self.emit_expr(expr.left)
            self.emit_expr(expr.right)

            arith_map = {
                "+": OP_F64_ADD,
                "-": OP_F64_SUB,
                "*": OP_F64_MUL,
                "/": OP_F64_DIV,
            }
            cmp_map = {
                "==": OP_F64_EQ,
                "!=": OP_F64_NE,
                "<": OP_F64_LT,
                "<=": OP_F64_LE,
                ">": OP_F64_GT,
                ">=": OP_F64_GE,
            }

            if op in arith_map:
                self.emit(arith_map[op])
            elif op == "%":
                tmp_b = self._new_temp("mod_b")
                tmp_a = self._new_temp("mod_a")
                self.emit(OP_LOCAL_SET)
                self.emit_bytes(encode_uleb128(tmp_b))
                self.emit(OP_LOCAL_SET)
                self.emit_bytes(encode_uleb128(tmp_a))
                self.emit(OP_LOCAL_GET)
                self.emit_bytes(encode_uleb128(tmp_a))
                self.emit(OP_I32_TRUNC_F64_S)
                self.emit(OP_LOCAL_GET)
                self.emit_bytes(encode_uleb128(tmp_b))
                self.emit(OP_I32_TRUNC_F64_S)
                self.emit(OP_I32_REM_S)
                self.emit_bool_to_f64()
            elif op in cmp_map:
                self.emit(cmp_map[op])
                self.emit_bool_to_f64()
            else:
                raise SikharCompileError(
                    f"Unsupported binary operator '{op}' in WASM backend",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )

        elif isinstance(expr, FunctionCall):
            if not isinstance(expr.callee, Identifier):
                raise SikharCompileError(
                    "WASM backend currently supports direct named function calls only",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )
            fn_name = expr.callee.name

            # Builtin: lamba(list) -> f64
            if fn_name == "lamba" and len(expr.arguments) == 1:
                self.emit_expr(expr.arguments[0])
                self.emit(OP_I32_TRUNC_F64_U)
                self.emit(OP_I32_LOAD)
                self.emit(0x02)
                self.emit_bytes(encode_uleb128(0))
                self.emit(OP_F64_CONVERT_I32_U)
                return

            if fn_name not in self.compiler.functions:
                raise SikharCompileError(
                    f"Undefined function '{fn_name}' in WASM compilation",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )
            fn_info = self.compiler.functions[fn_name]
            if len(expr.arguments) != fn_info.arity:
                raise SikharCompileError(
                    f"Function '{fn_name}' expects {fn_info.arity} arguments, got {len(expr.arguments)}",
                    filename=self.compiler.filename,
                    line=expr.line,
                    column=expr.column,
                )
            for arg in expr.arguments:
                self.emit_expr(arg)
            self.emit(OP_CALL)
            self.emit_bytes(encode_uleb128(fn_info.index))

        else:
            raise SikharCompileError(
                f"Expression '{type(expr).__name__}' is not yet supported in the WASM backend",
                filename=self.compiler.filename,
                line=expr.line,
                column=expr.column,
            )

    def finalize(self) -> bytes:
        self.emit_f64_const(0.0)
        self.emit(OP_END)

        # Group extra locals by consecutive type for compact WASM encoding
        groups: List[bytes] = []
        i = self.param_count
        while i < self.next_local_idx:
            cur_type = self.local_types.get(i, VAL_F64)
            count = 1
            while (i + count) < self.next_local_idx and self.local_types.get(i + count, VAL_F64) == cur_type:
                count += 1
            groups.append(encode_uleb128(count) + bytes([cur_type]))
            i += count

        body = encode_vec(groups) + bytes(self.code)
        return encode_uleb128(len(body)) + body


class WasmCompiler:
    """Compiles a Sikhar AST Program into a standalone WebAssembly (.wasm) binary."""

    def __init__(self, filename: str = "<stdin>"):
        self.filename = filename
        self.type_signatures: List[Tuple[Tuple[int, ...], Tuple[int, ...]]] = []
        self.functions: Dict[str, _FuncInfo] = {}
        self.dekha_import_index: int = 0
        self.dekha_str_import_index: int = 1
        self.data_buffer = bytearray()
        self.string_pool: Dict[str, Tuple[int, int]] = {}

    def intern_string(self, text: str) -> Tuple[int, int]:
        """Store UTF-8 string bytes in the Linear Memory data section and return (ptr, len)."""
        if text in self.string_pool:
            return self.string_pool[text]
        encoded = text.encode("utf-8")
        ptr = len(self.data_buffer)
        self.data_buffer.extend(encoded)
        self.string_pool[text] = (ptr, len(encoded))
        return ptr, len(encoded)

    def _intern_type(self, params: Tuple[int, ...], results: Tuple[int, ...]) -> int:
        sig = (params, results)
        if sig in self.type_signatures:
            return self.type_signatures.index(sig)
        self.type_signatures.append(sig)
        return len(self.type_signatures) - 1

    def compile(self, program: Program) -> bytes:
        # Import 0: env.dekha(f64) -> ()
        dekha_type_idx = self._intern_type((VAL_F64,), ())
        self.dekha_import_index = 0
        # Import 1: env.dekha_str(i32, i32) -> ()
        dekha_str_type_idx = self._intern_type((VAL_I32, VAL_I32), ())
        self.dekha_str_import_index = 1

        top_stmts: List[Statement] = []
        defined_funcs: List[_FuncInfo] = []

        for stmt in program.statements:
            if isinstance(stmt, FunctionDeclaration):
                type_idx = self._intern_type(tuple([VAL_F64] * len(stmt.parameters)), (VAL_F64,))
                fn_idx = 2 + len(defined_funcs)  # +2 for imported env.dekha & env.dekha_str
                info = _FuncInfo(
                    name=stmt.name,
                    index=fn_idx,
                    arity=len(stmt.parameters),
                    type_index=type_idx,
                    params=list(stmt.parameters),
                    body_stmts=list(stmt.body.statements),
                )
                defined_funcs.append(info)
                self.functions[stmt.name] = info
            else:
                top_stmts.append(stmt)

        if top_stmts or "main" not in self.functions:
            main_type_idx = self._intern_type((), (VAL_F64,))
            main_idx = 2 + len(defined_funcs)
            main_info = _FuncInfo(
                name="main",
                index=main_idx,
                arity=0,
                type_index=main_type_idx,
                params=[],
                body_stmts=top_stmts,
            )
            defined_funcs.append(main_info)

        # Compile bodies first so string_pool/data_buffer are populated before Global/Data sections
        code_bodies: List[bytes] = []
        for fn in defined_funcs:
            builder = _FuncBuilder(self, fn.name, fn.params)
            builder.emit_stmts(fn.body_stmts)
            code_bodies.append(builder.finalize())

        # Align heap_ptr to 8 bytes right after static string data (minimum offset 16)
        data_len = len(self.data_buffer)
        heap_start = max(16, (data_len + 7) & ~7)

        type_section = encode_section(
            SEC_TYPE,
            encode_vec([encode_func_type(params, results) for params, results in self.type_signatures]),
        )

        import_entries = [
            encode_str("env") + encode_str("dekha") + bytes([KIND_FUNC]) + encode_uleb128(dekha_type_idx),
            encode_str("env") + encode_str("dekha_str") + bytes([KIND_FUNC]) + encode_uleb128(dekha_str_type_idx),
        ]
        import_section = encode_section(SEC_IMPORT, encode_vec(import_entries))

        func_section = encode_section(
            SEC_FUNCTION,
            encode_vec([encode_uleb128(fn.type_index) for fn in defined_funcs]),
        )

        # 1 page = 64 KiB linear memory (expandable up to 16 pages = 1 MiB)
        memory_section = encode_section(SEC_MEMORY, encode_vec([bytes([0x01]) + encode_uleb128(1) + encode_uleb128(16)]))

        # Mutable i32 global 0: bump allocator `heap_ptr`
        global_init = bytes([OP_I32_CONST]) + encode_sleb128(heap_start) + bytes([OP_END])
        global_section = encode_section(SEC_GLOBAL, encode_vec([bytes([VAL_I32, 0x01]) + global_init]))

        exports = [
            encode_str("memory") + bytes([KIND_MEMORY]) + encode_uleb128(0),
            *[
                encode_str(fn.name) + bytes([KIND_FUNC]) + encode_uleb128(fn.index)
                for fn in defined_funcs
            ],
        ]
        export_section = encode_section(SEC_EXPORT, encode_vec(exports))

        code_section = encode_section(SEC_CODE, encode_vec(code_bodies))

        sections = [
            WASM_MAGIC,
            WASM_VERSION,
            type_section,
            import_section,
            func_section,
            memory_section,
            global_section,
            export_section,
            code_section,
        ]

        if data_len > 0:
            data_offset = bytes([OP_I32_CONST]) + encode_sleb128(0) + bytes([OP_END])
            seg = bytes([0x00]) + data_offset + encode_uleb128(data_len) + bytes(self.data_buffer)
            sections.append(encode_section(SEC_DATA, encode_vec([seg])))

        return b"".join(sections)


def compile_source_to_wasm(source: str, filename: str = "<stdin>") -> bytes:
    """Compile Sikhar source text directly into WebAssembly (.wasm) bytes."""
    from ..lexer.lexer import Lexer
    from ..parser.parser import Parser

    tokens = Lexer(source, filename).tokenize()
    ast = Parser(tokens, source, filename).parse()
    return WasmCompiler(filename).compile(ast)


def compile_file_to_wasm(source_path: str, output_path: Optional[str] = None) -> str:
    """Compile a .sk source file into a .wasm binary file."""
    src = Path(source_path)
    if not src.exists():
        raise FileNotFoundError(f"Source file '{source_path}' does not exist.")

    out = src.with_suffix(".wasm") if output_path is None else Path(output_path)
    wasm_bytes = compile_source_to_wasm(src.read_text(encoding="utf-8"), str(src))
    out.write_bytes(wasm_bytes)
    return str(out)
