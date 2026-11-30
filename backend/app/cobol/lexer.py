"""Fixed-format COBOL lexer with source locations (see docs/COBOL_SUBSET.md)."""
from __future__ import annotations

import re
from dataclasses import dataclass


class UnsupportedSyntax(Exception):
    """Raised for syntax outside the documented subset. Always carries a location."""

    def __init__(self, message: str, line: int = 0, col: int = 0):
        super().__init__(f"line {line}, col {col}: {message}")
        self.message, self.line, self.col = message, line, col

    def as_dict(self) -> dict:
        return {"message": self.message, "line": self.line, "col": self.col}


@dataclass(frozen=True)
class Token:
    kind: str  # WORD, NUM, STR, OP, PERIOD, PIC, LPAREN, RPAREN
    value: str
    line: int
    col: int  # 1-based source column

    @property
    def upper(self) -> str:
        return self.value.upper() if self.kind == "WORD" else self.value


_TOKEN_RE = re.compile(
    r"""(?P<STR>"[^"]*"|'[^']*')
      |(?P<NUM>\d+(?:\.\d+)?(?![\w-]))
      |(?P<WORD>[A-Za-z0-9][A-Za-z0-9-]*)
      |(?P<OP>>=|<=|\*\*|[=<>+\-*/])
      |(?P<LPAREN>\()
      |(?P<RPAREN>\))
      |(?P<PERIOD>\.(?=\s|$))
      |(?P<COMMA>[,;](?=\s|$))
      |(?P<SPACE>\s+)""",
    re.VERBOSE,
)


def code_lines(source: str):
    """Yield (line_no, code_area_text, start_col) for non-comment fixed-format lines."""
    warnings: list[dict] = []
    out = []
    for n, raw in enumerate(source.splitlines(), 1):
        line = raw.rstrip("\r\n")
        if "\t" in line:
            raise UnsupportedSyntax("TAB characters are not supported in fixed format", n, line.index("\t") + 1)
        if len(line) < 7 or not line[6:].strip():
            continue
        ind = line[6]
        if ind in "*/":
            continue
        if ind == "-":
            raise UnsupportedSyntax("continuation lines are not supported", n, 7)
        if ind == "D":
            raise UnsupportedSyntax("debugging lines are not supported", n, 7)
        if ind != " ":
            raise UnsupportedSyntax(f"invalid indicator character {ind!r}", n, 7)
        if len(line) > 72 and line[72:].strip():
            warnings.append({"line": n, "message": "text after column 72 ignored (sequence area)"})
        text = line[7:72]
        if text.lstrip().startswith(">>"):
            raise UnsupportedSyntax("compiler directives are not supported", n, 8)
        out.append((n, text, 8))
    return out, warnings


def tokenize(source: str) -> tuple[list[Token], list[dict]]:
    lines, warnings = code_lines(source)
    tokens: list[Token] = []
    for n, text, base in lines:
        pos = 0
        while pos < len(text):
            prev = tokens[-1] if tokens else None
            if prev and (prev.upper in ("PIC", "PICTURE") or (prev.upper == "IS" and len(tokens) > 1 and tokens[-2].upper in ("PIC", "PICTURE"))):
                m = re.compile(r"\s*").match(text, pos)
                pos = m.end()
                if pos >= len(text):
                    break
                if prev.upper == "IS" or text[pos:pos + 3].upper() != "IS ":
                    m = re.compile(r"\S+").match(text, pos)
                    pic = m.group(0)
                    period = pic.endswith(".")
                    if period:
                        pic = pic[:-1]
                    tokens.append(Token("PIC", pic.upper(), n, base + pos))
                    if period:
                        tokens.append(Token("PERIOD", ".", n, base + pos + len(pic)))
                    pos = m.end()
                    continue
            m = _TOKEN_RE.match(text, pos)
            if not m:
                raise UnsupportedSyntax(f"unexpected character {text[pos]!r}", n, base + pos)
            kind = m.lastgroup
            if kind not in ("SPACE", "COMMA"):
                tokens.append(Token(kind, m.group(0), n, base + pos))
            pos = m.end()
    return tokens, warnings
