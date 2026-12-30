"""
Sikhar Abstract Syntax Tree (AST) Node Definitions
Clean, typed hierarchy for expressions and statements.
"""

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class ASTNode:
    line: int = 1
    column: int = 1


# ==========================================
# Expressions
# ==========================================

class Expression(ASTNode):
    pass


@dataclass
class Literal(Expression):
    value: Any = None
    literal_type: str = "null"  # "number", "decimal", "text", "boolean", "null"


@dataclass
class Identifier(Expression):
    name: str = ""


@dataclass
class BinaryExpression(Expression):
    left: Expression = field(default_factory=Expression)
    operator: str = ""
    right: Expression = field(default_factory=Expression)


@dataclass
class UnaryExpression(Expression):
    operator: str = ""
    operand: Expression = field(default_factory=Expression)


@dataclass
class FunctionCall(Expression):
    callee: Expression = field(default_factory=Expression)
    arguments: List[Expression] = field(default_factory=list)


@dataclass
class ListLiteral(Expression):
    elements: List[Expression] = field(default_factory=list)


@dataclass
class MapLiteral(Expression):
    entries: List[Tuple[Expression, Expression]] = field(default_factory=list)


@dataclass
class IndexExpression(Expression):
    target: Expression = field(default_factory=Expression)
    index: Expression = field(default_factory=Expression)


@dataclass
class SliceExpression(Expression):
    target: Expression = field(default_factory=Expression)
    start: Optional[Expression] = None
    end: Optional[Expression] = None
    step: Optional[Expression] = None


@dataclass
class MemberExpression(Expression):
    target: Expression = field(default_factory=Expression)
    property_name: str = ""


@dataclass
class ImportExpression(Expression):
    module_path: str = ""
    is_std: bool = False


# ==========================================
# Statements
# ==========================================

class Statement(ASTNode):
    pass


@dataclass
class Program(ASTNode):
    statements: List[Statement] = field(default_factory=list)


@dataclass
class Block(Statement):
    statements: List[Statement] = field(default_factory=list)


@dataclass
class FunctionExpression(Expression):
    name: Optional[str] = None
    parameters: List[str] = field(default_factory=list)
    body: Block = field(default_factory=Block)


@dataclass
class VariableDeclaration(Statement):
    name: str = ""
    type_annotation: Optional[str] = None
    initializer: Optional[Expression] = None


@dataclass
class ConstantDeclaration(Statement):
    name: str = ""
    type_annotation: Optional[str] = None
    initializer: Expression = field(default_factory=Expression)


@dataclass
class Assignment(Statement):
    target: Expression = field(default_factory=Expression)
    value: Expression = field(default_factory=Expression)


@dataclass
class DekhaStatement(Statement):
    expression: Expression = field(default_factory=Expression)


@dataclass
class IfStatement(Statement):
    condition: Expression = field(default_factory=Expression)
    then_branch: Block = field(default_factory=Block)
    elif_branches: List[Tuple[Expression, Block]] = field(default_factory=list)
    else_branch: Optional[Block] = None


@dataclass
class WhileStatement(Statement):
    condition: Expression = field(default_factory=Expression)
    body: Block = field(default_factory=Block)


@dataclass
class ForStatement(Statement):
    var_name: str = ""
    iterable: Expression = field(default_factory=Expression)
    body: Block = field(default_factory=Block)


@dataclass
class BreakStatement(Statement):
    pass


@dataclass
class ContinueStatement(Statement):
    pass


@dataclass
class FunctionDeclaration(Statement):
    name: str = ""
    parameters: List[str] = field(default_factory=list)
    defaults: dict[str, Expression] = field(default_factory=dict)
    body: Block = field(default_factory=Block)


@dataclass
class ReturnStatement(Statement):
    value: Optional[Expression] = None


@dataclass
class TryStatement(Statement):
    try_block: Block = field(default_factory=Block)
    catch_var: Optional[str] = None
    catch_block: Optional[Block] = None
    finally_block: Optional[Block] = None


@dataclass
class MatchArm(ASTNode):
    pattern: Optional[Expression] = None  # None represents wildcard '_' / 'natra'
    body: Block = field(default_factory=Block)


@dataclass
class MatchStatement(Statement):
    subject: Expression = field(default_factory=Expression)
    arms: List[MatchArm] = field(default_factory=list)


@dataclass
class ThrowStatement(Statement):
    expression: Expression = field(default_factory=Expression)


@dataclass
class ExpressionStatement(Statement):
    expression: Expression = field(default_factory=Expression)


@dataclass
class ExportStatement(Statement):
    declaration: Optional[Statement] = None
    symbol_name: Optional[str] = None


@dataclass
class AssertStatement(Statement):
    condition: Expression = field(default_factory=Expression)
    message: Optional[Expression] = None


@dataclass
class ThisExpression(Expression):
    pass


@dataclass
class SuperExpression(Expression):
    method_name: str = ""


@dataclass
class PropertyDeclaration(ASTNode):
    name: str = ""
    default_value: Optional[Expression] = None
    is_private: bool = False
    is_static: bool = False


@dataclass
class MethodDeclaration(ASTNode):
    func: FunctionDeclaration = field(default_factory=FunctionDeclaration)
    is_private: bool = False
    is_static: bool = False
    is_override: bool = False
    is_abstract: bool = False


@dataclass
class ClassDeclaration(Statement):
    name: str = ""
    superclass: Optional[str] = None
    interfaces: List[str] = field(default_factory=list)
    constructor: Optional[FunctionDeclaration] = None
    properties: List[PropertyDeclaration] = field(default_factory=list)
    methods: List[FunctionDeclaration] = field(default_factory=list)
    method_meta: List[MethodDeclaration] = field(default_factory=list)
    is_abstract: bool = False


@dataclass
class InterfaceDeclaration(Statement):
    name: str = ""
    required_methods: List[Tuple[str, int]] = field(default_factory=list)  # (name, arity)
