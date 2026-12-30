"""
Sikhar Optimizer Pass
Performs safe, semantics-preserving optimizations before bytecode generation:
  - Constant folding (arithmetic, comparisons, unary negation/not)
  - Constant branch elimination (`yadi sacho { ... }`, `yadi jutho { ... }`)
  - Dead code elimination (statements after `farka`, `rok`, `jaari`, or `fal`)
"""

from dataclasses import replace
from typing import Dict, List, Tuple

from ..interpreter.values import is_truthy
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
    IfStatement,
    IndexExpression,
    SliceExpression,
    ListLiteral,
    Literal,
    MapLiteral,
    MatchArm,
    MatchStatement,
    MemberExpression,
    Program,
    ReturnStatement,
    Statement,
    ThrowStatement,
    TryStatement,
    UnaryExpression,
    VariableDeclaration,
    WhileStatement,
)


class Optimizer:
    def __init__(self):
        self.stats: Dict[str, int] = {
            "constants_folded": 0,
            "branches_eliminated": 0,
            "dead_stmts_removed": 0,
        }

    def optimize(self, program: Program) -> Program:
        stmts = self._optimize_stmt_list(program.statements)
        return Program(line=program.line, column=program.column, statements=stmts)

    def _optimize_stmt_list(self, stmts: List[Statement]) -> List[Statement]:
        result: List[Statement] = []
        for idx, stmt in enumerate(stmts):
            opt_stmt = self._optimize_stmt(stmt)
            if opt_stmt is None:
                continue
            if isinstance(opt_stmt, Block):
                # Flatten constant-folded branch blocks carefully only when safe (skip to keep scopes)
                result.append(opt_stmt)
            else:
                result.append(opt_stmt)

            if isinstance(opt_stmt, (ReturnStatement, BreakStatement, ContinueStatement, ThrowStatement)):
                removed = len(stmts) - idx - 1
                if removed > 0:
                    self.stats["dead_stmts_removed"] += removed
                break
        return result

    def _optimize_block(self, block: Block) -> Block:
        return Block(
            line=block.line,
            column=block.column,
            statements=self._optimize_stmt_list(block.statements),
        )

    def _optimize_stmt(self, stmt: Statement) -> Statement | None:
        if isinstance(stmt, VariableDeclaration):
            init = self._optimize_expr(stmt.initializer) if stmt.initializer is not None else None
            return replace(stmt, initializer=init)

        if isinstance(stmt, ConstantDeclaration):
            return replace(stmt, initializer=self._optimize_expr(stmt.initializer))

        if isinstance(stmt, Assignment):
            return replace(stmt, target=self._optimize_expr(stmt.target), value=self._optimize_expr(stmt.value))

        if isinstance(stmt, DekhaStatement):
            return replace(stmt, expression=self._optimize_expr(stmt.expression))

        if isinstance(stmt, ExpressionStatement):
            return replace(stmt, expression=self._optimize_expr(stmt.expression))

        if isinstance(stmt, ReturnStatement):
            val = self._optimize_expr(stmt.value) if stmt.value is not None else None
            return replace(stmt, value=val)

        if isinstance(stmt, ThrowStatement):
            return replace(stmt, expression=self._optimize_expr(stmt.expression))

        if isinstance(stmt, AssertStatement):
            cond = self._optimize_expr(stmt.condition)
            msg = self._optimize_expr(stmt.message) if stmt.message is not None else None
            return replace(stmt, condition=cond, message=msg)

        if isinstance(stmt, Block):
            return self._optimize_block(stmt)

        if isinstance(stmt, IfStatement):
            cond = self._optimize_expr(stmt.condition)
            then_b = self._optimize_block(stmt.then_branch)
            elif_b: List[Tuple[Expression, Block]] = [
                (self._optimize_expr(c), self._optimize_block(b)) for c, b in stmt.elif_branches
            ]
            else_b = self._optimize_block(stmt.else_branch) if stmt.else_branch is not None else None

            if isinstance(cond, Literal) and not elif_b:
                self.stats["branches_eliminated"] += 1
                if is_truthy(cond.value):
                    return then_b
                if else_b is not None:
                    return else_b
                return None

            return IfStatement(
                line=stmt.line,
                column=stmt.column,
                condition=cond,
                then_branch=then_b,
                elif_branches=elif_b,
                else_branch=else_b,
            )

        if isinstance(stmt, WhileStatement):
            cond = self._optimize_expr(stmt.condition)
            if isinstance(cond, Literal) and not is_truthy(cond.value):
                self.stats["branches_eliminated"] += 1
                return None
            return replace(stmt, condition=cond, body=self._optimize_block(stmt.body))

        if isinstance(stmt, ForStatement):
            return replace(
                stmt,
                iterable=self._optimize_expr(stmt.iterable),
                body=self._optimize_block(stmt.body),
            )

        if isinstance(stmt, FunctionDeclaration):
            return replace(stmt, body=self._optimize_block(stmt.body))

        if isinstance(stmt, ClassDeclaration):
            ctor = replace(stmt.constructor, body=self._optimize_block(stmt.constructor.body)) if stmt.constructor else None
            methods = [replace(m, body=self._optimize_block(m.body)) for m in stmt.methods]
            props = [
                replace(p, default_value=self._optimize_expr(p.default_value)) if p.default_value is not None else p
                for p in stmt.properties
            ]
            metas = [
                replace(meta, func=replace(meta.func, body=self._optimize_block(meta.func.body)))
                for meta in stmt.method_meta
            ]
            return replace(stmt, constructor=ctor, methods=methods, properties=props, method_meta=metas)

        if isinstance(stmt, TryStatement):
            return replace(
                stmt,
                try_block=self._optimize_block(stmt.try_block),
                catch_block=self._optimize_block(stmt.catch_block) if stmt.catch_block is not None else None,
                finally_block=self._optimize_block(stmt.finally_block) if stmt.finally_block is not None else None,
            )

        if isinstance(stmt, MatchStatement):
            subj = self._optimize_expr(stmt.subject)
            arms = [
                MatchArm(
                    line=a.line,
                    column=a.column,
                    pattern=self._optimize_expr(a.pattern) if a.pattern is not None else None,
                    body=self._optimize_block(a.body),
                )
                for a in stmt.arms
            ]
            return replace(stmt, subject=subj, arms=arms)

        if isinstance(stmt, ExportStatement):
            if stmt.declaration is not None:
                opt_decl = self._optimize_stmt(stmt.declaration)
                return replace(stmt, declaration=opt_decl)
            return stmt

        return stmt

    def _optimize_expr(self, expr: Expression) -> Expression:
        if isinstance(expr, UnaryExpression):
            operand = self._optimize_expr(expr.operand)
            if isinstance(operand, Literal):
                if expr.operator == "-" and isinstance(operand.value, (int, float)) and not isinstance(operand.value, bool):
                    self.stats["constants_folded"] += 1
                    val = -operand.value
                    return Literal(line=expr.line, column=expr.column, value=val, literal_type="decimal" if isinstance(val, float) else "number")
                if expr.operator in ("!", "not", "hoina", "chaina"):
                    self.stats["constants_folded"] += 1
                    return Literal(line=expr.line, column=expr.column, value=not is_truthy(operand.value), literal_type="boolean")
            return replace(expr, operand=operand)

        if isinstance(expr, BinaryExpression):
            left = self._optimize_expr(expr.left)
            right = self._optimize_expr(expr.right)
            op = expr.operator

            if isinstance(left, Literal) and isinstance(right, Literal):
                lv, rv = left.value, right.value
                is_num_pair = (
                    isinstance(lv, (int, float))
                    and not isinstance(lv, bool)
                    and isinstance(rv, (int, float))
                    and not isinstance(rv, bool)
                )
                if is_num_pair:
                    if op in ("+", "-", "*"):
                        val = lv + rv if op == "+" else (lv - rv if op == "-" else lv * rv)
                        self.stats["constants_folded"] += 1
                        return Literal(line=expr.line, column=expr.column, value=val, literal_type="decimal" if isinstance(val, float) else "number")
                    if op == "/" and rv != 0:
                        if isinstance(lv, int) and isinstance(rv, int) and lv % rv == 0:
                            val = lv // rv
                            ltype = "number"
                        else:
                            val = lv / rv
                            ltype = "decimal"
                        self.stats["constants_folded"] += 1
                        return Literal(line=expr.line, column=expr.column, value=val, literal_type=ltype)
                    if op == "%" and rv != 0:
                        val = lv % rv
                        self.stats["constants_folded"] += 1
                        return Literal(line=expr.line, column=expr.column, value=val, literal_type="decimal" if isinstance(val, float) else "number")
                    if op in ("<", "<=", ">", ">=", "==", "!="):
                        res = {
                            "<": lv < rv,
                            "<=": lv <= rv,
                            ">": lv > rv,
                            ">=": lv >= rv,
                            "==": lv == rv,
                            "!=": lv != rv,
                        }[op]
                        self.stats["constants_folded"] += 1
                        return Literal(line=expr.line, column=expr.column, value=res, literal_type="boolean")
                elif op == "+" and isinstance(lv, str) and isinstance(rv, str) and left.literal_type == "text" and right.literal_type == "text":
                    # Only fold plain strings without interpolation braces
                    if "{" not in lv and "{" not in rv and "\0" not in lv and "\0" not in rv:
                        self.stats["constants_folded"] += 1
                        return Literal(line=expr.line, column=expr.column, value=lv + rv, literal_type="text")

            return replace(expr, left=left, right=right)

        if isinstance(expr, FunctionCall):
            return replace(
                expr,
                callee=self._optimize_expr(expr.callee),
                arguments=[self._optimize_expr(a) for a in expr.arguments],
            )

        if isinstance(expr, ListLiteral):
            return replace(expr, elements=[self._optimize_expr(e) for e in expr.elements])

        if isinstance(expr, MapLiteral):
            return replace(expr, entries=[(self._optimize_expr(k), self._optimize_expr(v)) for k, v in expr.entries])

        if isinstance(expr, IndexExpression):
            return replace(expr, target=self._optimize_expr(expr.target), index=self._optimize_expr(expr.index))

        if isinstance(expr, SliceExpression):
            return replace(
                expr,
                target=self._optimize_expr(expr.target),
                start=self._optimize_expr(expr.start) if expr.start is not None else None,
                end=self._optimize_expr(expr.end) if expr.end is not None else None,
                step=self._optimize_expr(expr.step) if expr.step is not None else None,
            )

        if isinstance(expr, MemberExpression):
            return replace(expr, target=self._optimize_expr(expr.target))

        if isinstance(expr, FunctionExpression):
            return replace(expr, body=self._optimize_block(expr.body))

        return expr


def optimize_program(program: Program) -> Tuple[Program, Dict[str, int]]:
    opt = Optimizer()
    return opt.optimize(program), opt.stats
