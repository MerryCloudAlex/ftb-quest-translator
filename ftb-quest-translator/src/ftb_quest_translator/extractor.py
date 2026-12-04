"""Extract player-facing strings while preserving the original SNBT text."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .lexer import Token, TokenType, tokenize

TRANSLATABLE_FIELDS = frozenset({"description", "title", "subtitle"})
# These subtrees contain technical metadata. A field named "title" or
# "description" inside them is not necessarily player-facing quest text.
NON_TRANSLATABLE_CONTAINERS = frozenset({
    "reward", "rewards",
    "dependency", "dependencies",
    "item", "items", "icon", "icons",
    "filter", "filters", "requirement", "requirements",
    "condition", "conditions",
    "tag", "nbt", "data",
    "ingredient", "ingredients",
    "input", "inputs", "output", "outputs",
    "cost", "costs", "fluid", "fluids",
})
PAGEBREAK_MARKER = "{@pagebreak}"
_FORMAT_CODE = re.compile(r"&[0-9a-fk-or]", re.IGNORECASE)
_PROTECTED_TAG = re.compile(r"\{@[^{}]*\}")


def protect_formatting(value: str) -> str:
    """Replace Minecraft formatting codes and inline tags with ASCII sentinels."""
    value = _FORMAT_CODE.sub(lambda match: f"[[FTB_FMT:{match.group(0)}]]", value)
    return _PROTECTED_TAG.sub(lambda match: f"[[FTB_TAG:{match.group(0)}]]", value)


@dataclass(frozen=True, slots=True)
class TextSpan:
    marker: str
    value: str
    content_start: int
    content_end: int
    quote: str


class ExtractionError(ValueError):
    """Raised when the source has malformed or unbalanced SNBT structure."""


class _Scanner:
    def __init__(self, source: str) -> None:
        self.source = source
        self.tokens = tokenize(source)
        self.position = 0
        self.spans: list[TextSpan] = []

    @property
    def current(self) -> Token:
        return self.tokens[self.position]

    def advance(self) -> Token:
        token = self.current
        if token.type is not TokenType.EOF:
            self.position += 1
        return token

    def fail(self, message: str) -> None:
        token = self.current
        raise ExtractionError(f"{message} at line {token.line}, column {token.column}")

    def parse(self) -> list[TextSpan]:
        self.parse_value()
        if self.current.type is not TokenType.EOF:
            self.fail("Unexpected content after root value")
        return self.spans

    def parse_value(self, field: str | None = None, blocked: bool = False) -> None:
        token = self.current
        if token.type is TokenType.LBRACE:
            self.parse_compound(blocked)
            return
        if token.type is TokenType.LBRACKET:
            self.parse_list(field, blocked)
            return
        if token.type is TokenType.STRING:
            self.advance()
            if not blocked and field in TRANSLATABLE_FIELDS and token.value and token.value != PAGEBREAK_MARKER:
                marker = f"@{len(self.spans) + 1}"
                self.spans.append(TextSpan(
                    marker, token.value, token.offset + 1, token.end_offset - 1,
                    token.quote or '"',
                ))
            return
        if token.type is TokenType.ATOM:
            self.advance()
            # Unquoted resource identifiers may contain colons, e.g.
            # minecraft:iron_ingot. Do not mistake these colons for key separators.
            while (self.current.type is TokenType.COLON
                   and self.tokens[self.position + 1].type is TokenType.ATOM):
                self.advance()
                self.advance()
            return
        self.fail("Expected a value")

    def parse_compound(self, blocked: bool = False) -> None:
        self.advance()
        while self.current.type is not TokenType.RBRACE:
            if self.current.type is TokenType.EOF:
                self.fail("Unclosed compound")
            key = self.current
            if key.type not in (TokenType.ATOM, TokenType.STRING):
                self.fail("Expected a compound key")
            self.advance()
            if self.current.type is not TokenType.COLON:
                self.fail("Expected ':' after compound key")
            self.advance()
            child_blocked = blocked or key.value.lower() in NON_TRANSLATABLE_CONTAINERS
            self.parse_value(key.value, child_blocked)
            if self.current.type is TokenType.COMMA:
                self.advance()
            elif self.current.type not in (TokenType.RBRACE, TokenType.ATOM, TokenType.STRING):
                self.fail("Expected another compound field or '}'")
        self.advance()

    def parse_list(self, field: str | None, blocked: bool = False) -> None:
        self.advance()
        if (self.current.type is TokenType.ATOM
                and self.current.value.upper() in {"B", "I", "L"}
                and self.tokens[self.position + 1].type is TokenType.SEMICOLON):
            self.advance()
            self.advance()
            while self.current.type is not TokenType.RBRACKET:
                if self.current.type is TokenType.EOF:
                    self.fail("Unclosed typed array")
                self.advance()
            self.advance()
            return
        while self.current.type is not TokenType.RBRACKET:
            if self.current.type is TokenType.EOF:
                self.fail("Unclosed list")
            if self.current.type is TokenType.COMMA:
                self.advance()
                continue
            before = self.position
            self.parse_value(field, blocked)
            if self.position == before:
                self.fail("Could not parse list element")
        self.advance()


def _escape_snbt_content(value: str, quote: str) -> str:
    """Escape translated content for the quote style already used in the file."""
    return (value.replace("\\", "\\\\")
                 .replace(quote, "\\" + quote)
                 .replace("\n", "\\n")
                 .replace("\r", "\\r")
                 .replace("\t", "\\t"))


def extract_text(source: str) -> tuple[str, dict[str, str]]:
    """Return a marker template and a marker-to-original-text dictionary."""
    spans = _Scanner(source).parse()
    template = source
    for span in reversed(spans):
        template = template[:span.content_start] + span.marker + template[span.content_end:]
    return template, {span.marker: protect_formatting(span.value) for span in spans}


def extract_file(source_path: Path, output_dir: Path | None = None) -> tuple[Path, Path]:
    """Write <name>.template.snbt and <name>.translation.json beside the source."""
    source_path = Path(source_path)
    output_dir = Path(output_dir) if output_dir else source_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    source = source_path.read_text(encoding="utf-8-sig")
    template, translations = extract_text(source)
    stem = source_path.stem
    template_path = output_dir / f"{stem}.template.snbt"
    translation_path = output_dir / f"{stem}.translation.json"
    template_path.write_text(template, encoding="utf-8")
    translation_path.write_text(
        json.dumps(translations, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return template_path, translation_path
