"""
Sikhar AST Tree-Walking Interpreter
Executes Sikhar AST nodes with full environment and error handling.
"""

from typing import Any, Callable, List, Optional
from ..parser.ast_nodes import (
    ASTNode,
    Program,
    Statement,
    Expression,
    Block,
    VariableDeclaration,
    ConstantDeclaration,
    Assignment,
    DekhaStatement,
    IfStatement,
    WhileStatement,
    ForStatement,
    BreakStatement,
    ContinueStatement,
    FunctionDeclaration,
    FunctionExpression,
    ReturnStatement,
    TryStatement,
    ThrowStatement,
    ExpressionStatement,
    ExportStatement,
    AssertStatement,
    ClassDeclaration,
    ThisExpression,
    SuperExpression,
    InterfaceDeclaration,
    MatchStatement,
    Literal,
    Identifier,
    BinaryExpression,
    UnaryExpression,
    FunctionCall,
    ListLiteral,
    MapLiteral,
    IndexExpression,
    SliceExpression,
    MemberExpression,
    ImportExpression,
)
from .environment import Environment
from .values import (
    SikharCallable,
    SikharFunction,
    SikharModule,
    SikharClass,
    SikharInstance,
    SikharBoundMethod,
    SikharInterface,
    ReturnSignal,
    BreakSignal,
    ContinueSignal,
    is_truthy,
    sikhar_stringify,
)
from ..runtime.builtins import register_builtins
from ..errors.error_types import (
    SikharRuntimeError,
    SikharTypeError,
    SikharIndexError,
    SikharKeyError,
    SikharDivisionByZeroError,
    SikharAssertionError,
    SikharUserThrowError,
)


class Interpreter:
    def __init__(
        self,
        source: str = "",
        filename: str = "<stdin>",
        output_fn: Optional[Callable[[str], None]] = None,
        input_fn: Optional[Callable[[str], str]] = None,
    ):
        self.source = source
        self.filename = filename
        self.output_fn = output_fn if output_fn is not None else print
        self.input_fn = input_fn if input_fn is not None else input

        # Global scope initialization
        self.globals = Environment()
        register_builtins(self.globals, self.output_fn, self.input_fn)
        self.current_env = self.globals
        self.call_stack: List[str] = []

    def _get_source_line(self, line_no: int) -> Optional[str]:
        if not self.source:
            return None
        lines = self.source.splitlines()
        if 1 <= line_no <= len(lines):
            return lines[line_no - 1]
        return None

    def interpret(self, program: Program) -> Any:
        """Interpret an entire Sikhar program."""
        result = None
        for stmt in program.statements:
            result = self.execute(stmt)
        return result

    def execute(self, stmt: Statement) -> Any:
        """Execute a single statement."""
        if isinstance(stmt, VariableDeclaration):
            return self._execute_var_decl(stmt)
        elif isinstance(stmt, ConstantDeclaration):
            return self._execute_const_decl(stmt)
        elif isinstance(stmt, Assignment):
            return self._execute_assignment(stmt)
        elif isinstance(stmt, DekhaStatement):
            return self._execute_dekha(stmt)
        elif isinstance(stmt, IfStatement):
            return self._execute_if(stmt)
        elif isinstance(stmt, WhileStatement):
            return self._execute_while(stmt)
        elif isinstance(stmt, ForStatement):
            return self._execute_for(stmt)
        elif isinstance(stmt, BreakStatement):
            raise BreakSignal()
        elif isinstance(stmt, ContinueStatement):
            raise ContinueSignal()
        elif isinstance(stmt, FunctionDeclaration):
            return self._execute_function_decl(stmt)
        elif isinstance(stmt, ClassDeclaration):
            return self._execute_class_decl(stmt)
        elif isinstance(stmt, InterfaceDeclaration):
            iface = SikharInterface(stmt.name, stmt.required_methods)
            self.current_env.define(stmt.name, iface)
            return None
        elif isinstance(stmt, ReturnStatement):
            return self._execute_return(stmt)
        elif isinstance(stmt, TryStatement):
            return self._execute_try_catch(stmt)
        elif isinstance(stmt, MatchStatement):
            return self._execute_match(stmt)
        elif isinstance(stmt, ThrowStatement):
            return self._execute_throw(stmt)
        elif isinstance(stmt, ExportStatement):
            if stmt.declaration is not None:
                return self.execute(stmt.declaration)
            return None
        elif isinstance(stmt, AssertStatement):
            cond_val = self.evaluate(stmt.condition)
            if not is_truthy(cond_val):
                msg = "Assertion failed ('jaach')"
                if stmt.message is not None:
                    msg = sikhar_stringify(self.evaluate(stmt.message))
                raise SikharAssertionError(
                    msg,
                    filename=self.filename,
                    line=stmt.line,
                    column=stmt.column,
                    source_line=self._get_source_line(stmt.line),
                )
            return None
        elif isinstance(stmt, ExpressionStatement):
            if isinstance(stmt.expression, ImportExpression):
                mod = self.evaluate(stmt.expression)
                mod_name = mod.name.split(".")[-1]
                self.current_env.define(mod_name, mod)
                return mod
            return self.evaluate(stmt.expression)
        elif isinstance(stmt, Block):
            return self.execute_block(stmt)
        else:
            raise SikharRuntimeError(
                f"Unknown statement type: {type(stmt).__name__}",
                filename=self.filename,
                line=stmt.line,
                column=stmt.column,
                source_line=self._get_source_line(stmt.line),
            )

    def execute_block(self, block: Block, env: Optional[Environment] = None) -> Any:
        """Execute a block of statements in a scoped environment."""
        previous_env = self.current_env
        self.current_env = env if env is not None else Environment(parent=previous_env)
        try:
            res = None
            for stmt in block.statements:
                res = self.execute(stmt)
            return res
        finally:
            self.current_env = previous_env

    def _execute_var_decl(self, stmt: VariableDeclaration) -> None:
        val = None
        if stmt.initializer is not None:
            val = self.evaluate(stmt.initializer)
        self.current_env.define(stmt.name, val, is_constant=False)

    def _execute_const_decl(self, stmt: ConstantDeclaration) -> None:
        val = self.evaluate(stmt.initializer)
        self.current_env.define(stmt.name, val, is_constant=True)

    def _execute_assignment(self, stmt: Assignment) -> Any:
        val = self.evaluate(stmt.value)
        source_line = self._get_source_line(stmt.line)

        if isinstance(stmt.target, Identifier):
            self.current_env.assign(
                stmt.target.name,
                val,
                filename=self.filename,
                line=stmt.line,
                column=stmt.column,
                source_line=source_line,
            )
            return val
        elif isinstance(stmt.target, IndexExpression):
            target_obj = self.evaluate(stmt.target.target)
            idx_val = self.evaluate(stmt.target.index)

            if isinstance(target_obj, list):
                if not isinstance(idx_val, int):
                    raise SikharTypeError(
                        f"List indices must be integers, got '{type(idx_val).__name__}'",
                        filename=self.filename,
                        line=stmt.line,
                        column=stmt.column,
                        source_line=source_line,
                    )
                if idx_val < 0 or idx_val >= len(target_obj):
                    raise SikharIndexError(
                        f"List index out of range: {idx_val} (size {len(target_obj)})",
                        filename=self.filename,
                        line=stmt.line,
                        column=stmt.column,
                        source_line=source_line,
                    )
                target_obj[idx_val] = val
                return val
            elif isinstance(target_obj, dict):
                target_obj[idx_val] = val
                return val
            else:
                raise SikharTypeError(
                    f"Cannot assign by index to type '{type(target_obj).__name__}'",
                    filename=self.filename,
                    line=stmt.line,
                    column=stmt.column,
                    source_line=source_line,
                )
        elif isinstance(stmt.target, MemberExpression):
            target_obj = self.evaluate(stmt.target.target)
            prop = stmt.target.property_name
            if isinstance(target_obj, SikharModule):
                target_obj.set_member(prop, val)
                return val
            elif isinstance(target_obj, SikharClass):
                target_obj.set_member(prop, val)
                return val
            elif isinstance(target_obj, SikharInstance):
                allow_priv = isinstance(stmt.target.target, ThisExpression)
                target_obj.set_member(prop, val, line=stmt.line, col=stmt.column, filename=self.filename, allow_private=allow_priv)
                return val
            elif isinstance(target_obj, dict):
                target_obj[prop] = val
                return val
            elif hasattr(target_obj, prop):
                setattr(target_obj, prop, val)
                return val
            raise SikharTypeError(
                f"Cannot assign property '{prop}' on type '{type(target_obj).__name__}'",
                filename=self.filename,
                line=stmt.line,
                column=stmt.column,
                source_line=source_line,
            )

        raise SikharRuntimeError(
            "Invalid assignment target",
            filename=self.filename,
            line=stmt.line,
            column=stmt.column,
            source_line=source_line,
        )

    def _execute_dekha(self, stmt: DekhaStatement) -> None:
        val = self.evaluate(stmt.expression)
        self.output_fn(sikhar_stringify(val))

    def _execute_if(self, stmt: IfStatement) -> Any:
        cond_val = self.evaluate(stmt.condition)
        if is_truthy(cond_val):
            return self.execute_block(stmt.then_branch)

        for elif_cond, elif_block in stmt.elif_branches:
            if is_truthy(self.evaluate(elif_cond)):
                return self.execute_block(elif_block)

        if stmt.else_branch is not None:
            return self.execute_block(stmt.else_branch)

        return None

    def _execute_while(self, stmt: WhileStatement) -> None:
        while is_truthy(self.evaluate(stmt.condition)):
            try:
                self.execute_block(stmt.body)
            except BreakSignal:
                break
            except ContinueSignal:
                continue

    def _execute_for(self, stmt: ForStatement) -> None:
        iterable = self.evaluate(stmt.iterable)
        source_line = self._get_source_line(stmt.line)

        items = []
        if isinstance(iterable, (list, tuple)):
            items = iterable
        elif isinstance(iterable, dict):
            items = list(iterable.keys())
        elif isinstance(iterable, str):
            items = list(iterable)
        else:
            raise SikharTypeError(
                f"Type '{type(iterable).__name__}' is not iterable in 'ko_lagi'",
                filename=self.filename,
                line=stmt.line,
                column=stmt.column,
                source_line=source_line,
            )

        for item in items:
            loop_env = Environment(parent=self.current_env)
            loop_env.define(stmt.var_name, item)
            try:
                self.execute_block(stmt.body, loop_env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue

    def _execute_function_decl(self, stmt: FunctionDeclaration) -> None:
        func = SikharFunction(stmt, self.current_env)
        self.current_env.define(stmt.name, func)

    def _execute_class_decl(self, stmt: ClassDeclaration) -> None:
        superclass: Optional[SikharClass] = None
        if stmt.superclass is not None:
            sup_val = self.current_env.get(stmt.superclass, filename=self.filename, line=stmt.line, column=stmt.column)
            if not isinstance(sup_val, SikharClass):
                raise SikharTypeError(
                    f"Parent '{stmt.superclass}' after 'sarne' must be a 'kaksha'",
                    filename=self.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            superclass = sup_val

        class_env = self.current_env
        if superclass is not None:
            class_env = Environment(parent=self.current_env)
            class_env.define("parent", superclass)

        constructor = SikharFunction(stmt.constructor, class_env) if stmt.constructor is not None else None
        methods: dict[str, SikharCallable] = {}
        static_members: dict[str, Any] = {}
        private_members: set[str] = set()
        default_fields: dict[str, Any] = {}
        abstract_methods: set[str] = set()

        for prop in stmt.properties:
            val = self.evaluate(prop.default_value) if prop.default_value is not None else None
            if prop.is_private:
                private_members.add(prop.name)
            if prop.is_static:
                static_members[prop.name] = val
            else:
                default_fields[prop.name] = val

        if stmt.method_meta:
            for meta in stmt.method_meta:
                m_name = meta.func.name
                if meta.is_override:
                    has_parent_method = superclass is not None and (
                        superclass.find_method(m_name) is not None or m_name in superclass.abstract_methods
                    )
                    if not has_parent_method:
                        raise SikharRuntimeError(
                            f"Method '{m_name}' marked 'feri' does not override any method in parent class",
                            filename=self.filename,
                            line=meta.line,
                            column=meta.column,
                        )
                if meta.is_private:
                    private_members.add(m_name)
                if meta.is_abstract:
                    abstract_methods.add(m_name)
                    continue
                fn = SikharFunction(meta.func, class_env)
                if meta.is_static:
                    static_members[m_name] = fn
                else:
                    methods[m_name] = fn
        else:
            methods = {m.name: SikharFunction(m, class_env) for m in stmt.methods}

        klass = SikharClass(
            name=stmt.name,
            methods=methods,
            constructor=constructor,
            superclass=superclass,
            static_members=static_members,
            private_members=private_members,
            default_fields=default_fields,
            abstract_methods=abstract_methods,
            is_abstract=stmt.is_abstract,
        )

        # Enforce inherited abstract methods for concrete classes
        if not stmt.is_abstract and superclass is not None:
            for req in superclass.abstract_methods:
                if klass.find_method(req) is None:
                    raise SikharRuntimeError(
                        f"Class '{stmt.name}' must implement abstract ('adhuro') method '{req}' from '{superclass.name}'",
                        filename=self.filename,
                        line=stmt.line,
                        column=stmt.column,
                    )

        # Enforce `niyam` interface contracts
        for iface_name in stmt.interfaces:
            iface_val = self.current_env.get(iface_name, filename=self.filename, line=stmt.line, column=stmt.column)
            if not isinstance(iface_val, SikharInterface):
                raise SikharTypeError(
                    f"'{iface_name}' after 'niyam' must be an interface",
                    filename=self.filename,
                    line=stmt.line,
                    column=stmt.column,
                )
            for m_name, m_arity in iface_val.required_methods:
                found = klass.find_method(m_name)
                if found is None:
                    raise SikharRuntimeError(
                        f"Class '{stmt.name}' does not implement method '{m_name}' required by niyam '{iface_name}'",
                        filename=self.filename,
                        line=stmt.line,
                        column=stmt.column,
                    )
                if found.arity != m_arity:
                    raise SikharTypeError(
                        f"Method '{m_name}' in '{stmt.name}' expects {found.arity} args, niyam '{iface_name}' requires {m_arity}",
                        filename=self.filename,
                        line=stmt.line,
                        column=stmt.column,
                    )

        self.current_env.define(stmt.name, klass)

    def _execute_return(self, stmt: ReturnStatement) -> None:
        val = None
        if stmt.value is not None:
            val = self.evaluate(stmt.value)
        raise ReturnSignal(val)

    def _execute_try_catch(self, stmt: TryStatement) -> Any:
        try:
            try:
                return self.execute_block(stmt.try_block)
            except SikharUserThrowError as err:
                if stmt.catch_block is None:
                    raise
                catch_env = Environment(parent=self.current_env)
                if stmt.catch_var:
                    catch_env.define(stmt.catch_var, err.thrown_value)
                return self.execute_block(stmt.catch_block, catch_env)
            except SikharRuntimeError as err:
                if stmt.catch_block is None:
                    raise
                catch_env = Environment(parent=self.current_env)
                if stmt.catch_var:
                    catch_env.define(stmt.catch_var, err.message)
                return self.execute_block(stmt.catch_block, catch_env)
        finally:
            if stmt.finally_block is not None:
                self.execute_block(stmt.finally_block)

    def _execute_match(self, stmt: MatchStatement) -> Any:
        subject_val = self.evaluate(stmt.subject)
        for arm in stmt.arms:
            if arm.pattern is None:
                return self.execute_block(arm.body)
            pattern_val = self.evaluate(arm.pattern)
            if type(subject_val) is type(pattern_val) and subject_val == pattern_val:
                return self.execute_block(arm.body)
            if isinstance(subject_val, (int, float)) and not isinstance(subject_val, bool) and isinstance(pattern_val, (int, float)) and not isinstance(pattern_val, bool) and subject_val == pattern_val:
                return self.execute_block(arm.body)
        return None

    def _execute_throw(self, stmt: ThrowStatement) -> None:
        val = self.evaluate(stmt.expression)
        raise SikharUserThrowError(
            val,
            filename=self.filename,
            line=stmt.line,
            column=stmt.column,
            source_line=self._get_source_line(stmt.line),
            call_stack=list(self.call_stack),
        )

    # ==========================================
    # Expression Evaluation
    # ==========================================

    def evaluate(self, expr: Expression) -> Any:
        """Evaluate an expression node."""
        source_line = self._get_source_line(expr.line)

        if isinstance(expr, Literal):
            if expr.literal_type == "text" and isinstance(expr.value, str):
                return self._interpolate_string(expr.value, expr.line, expr.column)
            return expr.value

        elif isinstance(expr, Identifier):
            return self.current_env.get(
                expr.name,
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        elif isinstance(expr, BinaryExpression):
            return self._eval_binary(expr)

        elif isinstance(expr, UnaryExpression):
            return self._eval_unary(expr)

        elif isinstance(expr, FunctionCall):
            return self._eval_call(expr)

        elif isinstance(expr, ListLiteral):
            return [self.evaluate(elem) for elem in expr.elements]

        elif isinstance(expr, MapLiteral):
            m = {}
            for k_expr, v_expr in expr.entries:
                key = self.evaluate(k_expr)
                val = self.evaluate(v_expr)
                m[key] = val
            return m

        elif isinstance(expr, IndexExpression):
            target = self.evaluate(expr.target)
            idx = self.evaluate(expr.index)

            if isinstance(target, list):
                if not isinstance(idx, int):
                    raise SikharTypeError(
                        f"List index must be an integer, got '{type(idx).__name__}'",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                if idx < 0 or idx >= len(target):
                    raise SikharIndexError(
                        f"List index out of range: {idx} (size {len(target)})",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                return target[idx]

            elif isinstance(target, dict):
                if idx not in target:
                    raise SikharKeyError(
                        f"Key '{idx}' not found in map",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                return target[idx]

            elif isinstance(target, str):
                if not isinstance(idx, int):
                    raise SikharTypeError(
                        f"String index must be an integer, got '{type(idx).__name__}'",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                if idx < 0 or idx >= len(target):
                    raise SikharIndexError(
                        f"String index out of range: {idx} (size {len(target)})",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                return target[idx]

            else:
                raise SikharTypeError(
                    f"Type '{type(target).__name__}' cannot be indexed",
                    filename=self.filename,
                    line=expr.line,
                    column=expr.column,
                    source_line=source_line,
                )

        elif isinstance(expr, SliceExpression):
            target = self.evaluate(expr.target)
            if not isinstance(target, (list, str)):
                raise SikharTypeError(
                    f"Cannot slice type '{type(target).__name__}' (expected list or text)",
                    filename=self.filename,
                    line=expr.line,
                    column=expr.column,
                    source_line=source_line,
                )
            start = self.evaluate(expr.start) if expr.start is not None else None
            end = self.evaluate(expr.end) if expr.end is not None else None
            step = self.evaluate(expr.step) if expr.step is not None else None
            return target[start:end:step]

        elif isinstance(expr, MemberExpression):
            target = self.evaluate(expr.target)
            prop = expr.property_name
            if isinstance(target, (SikharModule, SikharClass)):
                return target.get_member(prop, line=expr.line, col=expr.column, filename=self.filename)
            elif isinstance(target, SikharInstance):
                allow_priv = isinstance(expr.target, ThisExpression)
                return target.get_member(prop, line=expr.line, col=expr.column, filename=self.filename, allow_private=allow_priv)
            elif isinstance(target, dict):
                if prop in target:
                    return target[prop]
                raise SikharKeyError(f"Key '{prop}' not found in map", filename=self.filename, line=expr.line, column=expr.column, source_line=source_line)
            elif hasattr(target, prop):
                return getattr(target, prop)
            raise SikharTypeError(
                f"Cannot access property '{prop}' on type '{type(target).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        elif isinstance(expr, ThisExpression):
            return self.current_env.get(
                "yo",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        elif isinstance(expr, SuperExpression):
            parent_cls = self.current_env.get("parent", filename=self.filename, line=expr.line, column=expr.column)
            this_inst = self.current_env.get("yo", filename=self.filename, line=expr.line, column=expr.column)
            if expr.method_name in ("suruwat", "nirmaan"):
                ctor = parent_cls.find_constructor()
                if ctor is None:
                    raise SikharRuntimeError(f"Parent class '{parent_cls.name}' has no constructor", filename=self.filename, line=expr.line, column=expr.column)
                return SikharBoundMethod(this_inst, ctor)
            method = parent_cls.find_method(expr.method_name)
            if method is None:
                raise SikharRuntimeError(f"Parent class '{parent_cls.name}' has no method '{expr.method_name}'", filename=self.filename, line=expr.line, column=expr.column)
            return SikharBoundMethod(this_inst, method)

        elif isinstance(expr, ImportExpression):
            from ..runtime.module_loader import MODULE_LOADER
            return MODULE_LOADER.load_module(expr.module_path, self.filename, expr.line, expr.column)

        elif isinstance(expr, FunctionExpression):
            decl = FunctionDeclaration(
                line=expr.line,
                column=expr.column,
                name=expr.name or "(anonymous)",
                parameters=expr.parameters,
                body=expr.body,
            )
            return SikharFunction(decl, self.current_env)

        raise SikharRuntimeError(
            f"Unknown expression type: {type(expr).__name__}",
            filename=self.filename,
            line=expr.line,
            column=expr.column,
            source_line=source_line,
        )

    def _interpolate_string(self, text: str, line: int, col: int) -> str:
        if "{" not in text and "\0" not in text:
            return text

        parts = []
        i = 0
        n = len(text)
        while i < n:
            if text[i] == "\0" and i + 1 < n and text[i + 1] in ("{", "}"):
                parts.append(text[i + 1])
                i += 2
            elif text[i] == "{":
                depth = 1
                start = i + 1
                j = start
                in_str = False
                while j < n and depth > 0:
                    if text[j] == '"' and (j == 0 or text[j - 1] != "\\"):
                        in_str = not in_str
                    elif not in_str:
                        if text[j] == "{":
                            depth += 1
                        elif text[j] == "}":
                            depth -= 1
                    j += 1
                if depth > 0:
                    parts.append(text[i])
                    i += 1
                else:
                    expr_text = text[start:j - 1].strip()
                    parsed_expr = None
                    if expr_text:
                        try:
                            from ..lexer.lexer import Lexer
                            from ..parser.parser import Parser
                            expr_tokens = Lexer(expr_text, self.filename).tokenize()
                            p = Parser(expr_tokens, expr_text, self.filename)
                            cand = p._parse_expression()
                            p._skip_newlines()
                            if p._is_at_end():
                                parsed_expr = cand
                        except Exception:
                            parsed_expr = None

                    if parsed_expr is not None:
                        val = self.evaluate(parsed_expr)
                        parts.append(sikhar_stringify(val))
                    else:
                        parts.append(text[i:j])
                    i = j
            else:
                parts.append(text[i])
                i += 1
        return "".join(parts).replace("\0{", "{").replace("\0}", "}")

    def _eval_binary(self, expr: BinaryExpression) -> Any:
        op = expr.operator
        source_line = self._get_source_line(expr.line)

        # Short-circuit logical operators
        if op == "or":
            left_val = self.evaluate(expr.left)
            if is_truthy(left_val):
                return left_val
            return self.evaluate(expr.right)

        if op == "and":
            left_val = self.evaluate(expr.left)
            if not is_truthy(left_val):
                return left_val
            return self.evaluate(expr.right)

        left = self.evaluate(expr.left)
        right = self.evaluate(expr.right)

        if op == "+":
            if isinstance(left, str) or isinstance(right, str):
                return sikhar_stringify(left) + sikhar_stringify(right)
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                return left + right
            raise SikharTypeError(
                f"Unsupported operand types for '+': '{type(left).__name__}' and '{type(right).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if op == "-":
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                return left - right
            raise SikharTypeError(
                f"Unsupported operand types for '-': '{type(left).__name__}' and '{type(right).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if op == "*":
            if isinstance(left, str) and isinstance(right, int):
                return left * right
            if isinstance(left, list) and isinstance(right, int):
                return left * right
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                return left * right
            raise SikharTypeError(
                f"Unsupported operand types for '*': '{type(left).__name__}' and '{type(right).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if op == "/":
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                if right == 0:
                    raise SikharDivisionByZeroError(
                        "Division by zero",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                val = left / right
                # Return clean int if exact
                if val.is_integer() and isinstance(left, int) and isinstance(right, int):
                    return int(val)
                return val
            raise SikharTypeError(
                f"Unsupported operand types for '/': '{type(left).__name__}' and '{type(right).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if op == "%":
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                if right == 0:
                    raise SikharDivisionByZeroError(
                        "Modulo by zero",
                        filename=self.filename,
                        line=expr.line,
                        column=expr.column,
                        source_line=source_line,
                    )
                return left % right
            raise SikharTypeError(
                f"Unsupported operand types for '%': '{type(left).__name__}' and '{type(right).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if op == "==":
            return left == right

        if op == "!=":
            return left != right

        if op in ("<", "<=", ">", ">="):
            if type(left) != type(right) and not (isinstance(left, (int, float)) and isinstance(right, (int, float))):
                raise SikharTypeError(
                    f"Cannot compare different types with '{op}': '{type(left).__name__}' and '{type(right).__name__}'",
                    filename=self.filename,
                    line=expr.line,
                    column=expr.column,
                    source_line=source_line,
                )
            if op == "<":
                return left < right
            elif op == "<=":
                return left <= right
            elif op == ">":
                return left > right
            elif op == ">=":
                return left >= right

        raise SikharRuntimeError(
            f"Unknown operator: '{op}'",
            filename=self.filename,
            line=expr.line,
            column=expr.column,
            source_line=source_line,
        )

    def _eval_unary(self, expr: UnaryExpression) -> Any:
        operand = self.evaluate(expr.operand)
        source_line = self._get_source_line(expr.line)

        if expr.operator == "not":
            return not is_truthy(operand)

        if expr.operator == "-":
            if isinstance(operand, (int, float)):
                return -operand
            raise SikharTypeError(
                f"Unary '-' cannot be applied to type '{type(operand).__name__}'",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        raise SikharRuntimeError(
            f"Unknown unary operator: '{expr.operator}'",
            filename=self.filename,
            line=expr.line,
            column=expr.column,
            source_line=source_line,
        )

    def _eval_call(self, expr: FunctionCall) -> Any:
        callee = self.evaluate(expr.callee)
        args = [self.evaluate(arg) for arg in expr.arguments]
        source_line = self._get_source_line(expr.line)

        if not isinstance(callee, SikharCallable):
            name = getattr(expr.callee, "name", str(expr.callee))
            raise SikharTypeError(
                f"'{name}' is not callable",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        if isinstance(callee, SikharFunction) or hasattr(callee, "min_arity"):
            min_a = callee.min_arity
            max_a = callee.arity
            if len(args) < min_a or len(args) > max_a:
                expected_str = f"{min_a}..{max_a}" if min_a != max_a else f"{max_a}"
                raise SikharTypeError(
                    f"Function '{callee.name}' expects {expected_str} arguments, got {len(args)}",
                    filename=self.filename,
                    line=expr.line,
                    column=expr.column,
                    source_line=self._get_source_line(expr.line),
                )
        elif callee.arity != -1 and len(args) != callee.arity:
            raise SikharTypeError(
                f"Function '{getattr(callee, 'name', 'kaam')}' expects {callee.arity} arguments, but got {len(args)}",
                filename=self.filename,
                line=expr.line,
                column=expr.column,
                source_line=source_line,
            )

        fn_name = getattr(callee, "name", "kaam")
        frame_desc = f"{fn_name}() at {self.filename}:{expr.line}:{expr.column}"
        self.call_stack.append(frame_desc)

        try:
            return callee.call(self, args, expr.line, expr.column)
        finally:
            self.call_stack.pop()
