"""A small, safe formula language for computed columns.

Users write things like ``[temp] * 1.8 + 32`` or ``UPPER(TRIM([line]))``. The text is parsed here
into SQL; it is never passed to the database as written. Only numbers, quoted text, column
names, ``+ - * / %``, brackets and a short list of functions exist, so there is nothing to
inject and nothing that can run code.

Column names are written either bare (``temp``) or in square brackets (``[temp]``), which allows
spaces and non-Latin names. Text is written in single quotes; a quote inside is doubled.
"""

import re
from dataclasses import dataclass, field

MAX_LENGTH = 500
MAX_DEPTH = 40

NUMBER = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
IDENT = re.compile(r"[^\W\d]\w*", re.UNICODE)


class FormulaError(Exception):
    """The formula cannot be used. ``reason`` is a short code the interface can translate."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


@dataclass
class Compiled:
    sql: str
    kind: str  # "int" | "float" | "text"
    params: list[str] = field(default_factory=list)


def kind_of_column(type_name: str) -> str:
    upper = type_name.upper()
    if upper.startswith(("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT")):
        return "int"
    if upper.startswith(("USMALLINT", "UINTEGER", "UBIGINT", "UHUGEINT")):
        return "int"
    if upper.startswith(("FLOAT", "DOUBLE", "REAL", "DECIMAL")):
        return "float"
    return "text" if upper.startswith(("VARCHAR", "TEXT", "STRING")) else "other"


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@dataclass
class Token:
    kind: str  # number | string | column | ident | op | end
    text: str
    pos: int


def tokenize(source: str) -> list[Token]:
    if len(source) > MAX_LENGTH:
        raise FormulaError("too_long")
    tokens: list[Token] = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch.isspace():
            i += 1
        elif ch in "+-*/%(),":
            tokens.append(Token("op", ch, i))
            i += 1
        elif ch == "'":
            j, parts = i + 1, []
            while True:
                if j >= len(source):
                    raise FormulaError("unterminated_text", str(i))
                if source[j] == "'":
                    if source[j : j + 2] == "''":
                        parts.append("'")
                        j += 2
                        continue
                    break
                parts.append(source[j])
                j += 1
            tokens.append(Token("string", "".join(parts), i))
            i = j + 1
        elif ch == "[":
            end = source.find("]", i + 1)
            if end == -1 or end == i + 1:
                raise FormulaError("bad_column_reference", str(i))
            tokens.append(Token("column", source[i + 1 : end], i))
            i = end + 1
        elif ch.isdigit():
            match = NUMBER.match(source, i)
            assert match is not None  # noqa: S101 - isdigit() guarantees a match
            tokens.append(Token("number", match.group(), i))
            i = match.end()
        else:
            match = IDENT.match(source, i)
            if match is None:
                raise FormulaError("unexpected_character", f"{ch!r} at {i}")
            tokens.append(Token("ident", match.group(), i))
            i = match.end()
    tokens.append(Token("end", "", len(source)))
    return tokens


FUNCTIONS = {"ABS", "ROUND", "LOWER", "UPPER", "TRIM", "LENGTH", "CONCAT"}


class Parser:
    def __init__(self, source: str, columns: dict[str, str]) -> None:
        self.tokens = tokenize(source)
        self.index = 0
        self.columns = columns  # name -> kind ("int", "float", "text", "other")
        self.depth = 0

    # ---- helpers ---------------------------------------------------------------------

    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def take(self) -> Token:
        token = self.current
        self.index += 1
        return token

    def accept(self, *ops: str) -> str | None:
        if self.current.kind == "op" and self.current.text in ops:
            return self.take().text
        return None

    def column(self, name: str) -> Compiled:
        if name not in self.columns:
            raise FormulaError("unknown_column", name)
        kind = self.columns[name]
        if kind == "other":
            raise FormulaError("unsupported_column_type", name)
        return Compiled(quote(name), kind)

    # ---- grammar ---------------------------------------------------------------------

    def parse(self) -> Compiled:
        if self.current.kind == "end":
            raise FormulaError("empty")
        result = self.expression()
        if self.current.kind != "end":
            raise FormulaError("unexpected_token", self.current.text)
        return result

    def expression(self) -> Compiled:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("too_deep")
        left = self.term()
        while (op := self.accept("+", "-")) is not None:
            left = self.arithmetic(left, op, self.term())
        self.depth -= 1
        return left

    def term(self) -> Compiled:
        left = self.unary()
        while (op := self.accept("*", "/", "%")) is not None:
            left = self.arithmetic(left, op, self.unary())
        return left

    def unary(self) -> Compiled:
        if self.accept("-"):
            inner = self.unary()
            self.need_number(inner)
            return Compiled(f"(-{inner.sql})", inner.kind, inner.params)
        return self.primary()

    def primary(self) -> Compiled:
        token = self.take()
        if token.kind == "number":
            kind = "int" if token.text.isdigit() else "float"
            return Compiled(token.text if kind == "int" else repr(float(token.text)), kind)
        if token.kind == "string":
            return Compiled("?", "text", [token.text])
        if token.kind == "column":
            return self.column(token.text)
        if token.kind == "ident":
            if self.current.kind == "op" and self.current.text == "(":
                return self.call(token.text)
            return self.column(token.text)
        if token.kind == "op" and token.text == "(":
            inner = self.expression()
            if not self.accept(")"):
                raise FormulaError("missing_bracket")
            return Compiled(f"({inner.sql})", inner.kind, inner.params)
        raise FormulaError("unexpected_token", token.text or "end")

    def call(self, name: str) -> Compiled:
        upper = name.upper()
        if upper not in FUNCTIONS:
            raise FormulaError("unknown_function", name)
        self.take()  # "("
        args: list[Compiled] = []
        if not self.accept(")"):
            while True:
                args.append(self.expression())
                if self.accept(")"):
                    break
                if not self.accept(","):
                    raise FormulaError("missing_bracket")
        params = [p for a in args for p in a.params]
        return self.function(upper, args, params)

    def function(self, name: str, args: list[Compiled], params: list[str]) -> Compiled:
        def expect(count: int) -> None:
            if len(args) != count:
                raise FormulaError("wrong_argument_count", name)

        if name == "ABS":
            expect(1)
            self.need_number(args[0])
            return Compiled(f"abs({args[0].sql})", args[0].kind, params)
        if name == "ROUND":
            if len(args) not in (1, 2):
                raise FormulaError("wrong_argument_count", name)
            self.need_number(args[0])
            if len(args) == 2 and (args[1].kind != "int" or not args[1].sql.lstrip("(-").isdigit()):
                raise FormulaError("round_digits_must_be_a_whole_number")
            digits = f", {args[1].sql}" if len(args) == 2 else ""
            return Compiled(f"round(CAST({args[0].sql} AS DOUBLE){digits})", "float", params)
        if name in ("LOWER", "UPPER", "TRIM", "LENGTH"):
            expect(1)
            if args[0].kind != "text":
                raise FormulaError("needs_text", name)
            kind = "int" if name == "LENGTH" else "text"
            return Compiled(f"{name.lower()}({args[0].sql})", kind, params)
        # CONCAT
        if len(args) < 2:
            raise FormulaError("wrong_argument_count", name)
        parts = ", ".join(f"CAST({a.sql} AS VARCHAR)" for a in args)
        return Compiled(f"concat({parts})", "text", params)

    # ---- typing ----------------------------------------------------------------------

    @staticmethod
    def need_number(value: Compiled) -> None:
        if value.kind not in ("int", "float"):
            raise FormulaError("needs_number")

    def arithmetic(self, left: Compiled, op: str, right: Compiled) -> Compiled:
        self.need_number(left)
        self.need_number(right)
        params = left.params + right.params
        both_int = left.kind == "int" and right.kind == "int"
        if op in ("+", "-", "*"):
            return Compiled(
                f"({left.sql} {op} {right.sql})", "int" if both_int else "float", params
            )
        # Dividing by zero gives an empty value instead of stopping the whole job.
        if op == "/":
            sql = f"(CAST({left.sql} AS DOUBLE) / NULLIF({right.sql}, 0))"
            return Compiled(sql, "float", params)
        return Compiled(
            f"({left.sql} % NULLIF({right.sql}, 0))", "int" if both_int else "float", params
        )


def compile_formula(source: str, columns: list[dict[str, str]]) -> Compiled:
    """SQL, result kind and parameters for ``source`` over ``columns``."""
    kinds = {c["name"]: kind_of_column(c["type"]) for c in columns}
    return Parser(source, kinds).parse()


RESULT_TYPES = {"int": "BIGINT", "float": "DOUBLE", "text": "VARCHAR"}
