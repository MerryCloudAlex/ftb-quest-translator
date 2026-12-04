"""Recursive-descent parser for the structural subset of SNBT used by FTB Quests."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from .lexer import LexerError, Token, TokenType, tokenize


@dataclass(frozen=True, slots=True)
class Scalar:
    """A scalar value; raw spelling is retained and never numerically coerced."""
    value: str
    quoted: bool
    raw: str


@dataclass(frozen=True, slots=True)
class TypedArray:
    """An SNBT byte, int or long array."""
    element_type: str
    values: tuple[Scalar, ...]


Value: TypeAlias = "dict[str, Value] | list[Value] | Scalar | TypedArray"


class ParseError(ValueError):
    """A syntax error with source location."""

    def __init__(self, message: str, token: Token) -> None:
        super().__init__(f"{message} at line {token.line}, column {token.column}")
        self.line = token.line
        self.column = token.column


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.position = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.position]

    def _advance(self) -> Token:
        token = self.current
        if token.type is not TokenType.EOF:
            self.position += 1
        return token

    def _expect(self, token_type: TokenType, message: str) -> Token:
        if self.current.type is not token_type:
            raise ParseError(message, self.current)
        return self._advance()

    def _is_compound_key_start(self) -> bool:
        """Return whether the next tokens can begin a key:value pair."""
        return (
            self.current.type in (TokenType.STRING, TokenType.ATOM)
            and self.position + 1 < len(self.tokens)
            and self.tokens[self.position + 1].type is TokenType.COLON
        )

    def parse(self) -> Value:
        value = self._parse_value()
        if self.current.type is not TokenType.EOF:
            raise ParseError("Unexpected content after the root value", self.current)
        return value

    def _parse_key(self) -> str:
        token = self.current
        if token.type not in (TokenType.STRING, TokenType.ATOM):
            raise ParseError("Expected a compound key", token)
        self._advance()
        return token.value

    def _parse_compound(self) -> dict[str, Value]:
        self._expect(TokenType.LBRACE, "Expected '{'")
        result: dict[str, Value] = {}
        if self.current.type is TokenType.RBRACE:
            self._advance()
            return result
        while True:
            key = self._parse_key()
            self._expect(TokenType.COLON, "Expected ':' after compound key")
            if key in result:
                raise ParseError(f"Duplicate compound key {key!r}", self.current)
            result[key] = self._parse_value()

            if self.current.type is TokenType.RBRACE:
                self._advance()
                return result

            # Standard SNBT uses commas. FTB Quests files also commonly
            # separate compound fields by whitespace/newlines alone.
            if self.current.type is TokenType.COMMA:
                self._advance()
                if self.current.type is TokenType.RBRACE:
                    self._advance()
                    return result
                continue

            # Without a comma, accept only an unambiguous next key:value pair.
            if self._is_compound_key_start():
                continue

            raise ParseError("Expected ',', another compound key, or '}'", self.current)

    def _parse_list(self) -> Value:
        self._expect(TokenType.LBRACKET, "Expected '['")
        # Typed arrays use [B;...], [I;...] or [L;...].
        if (self.current.type is TokenType.ATOM and self.current.value.upper() in {"B", "I", "L"}
                and self.tokens[self.position + 1].type is TokenType.SEMICOLON):
            kind = self._advance().value.upper()
            self._advance()  # semicolon
            values: list[Scalar] = []
            if self.current.type is not TokenType.RBRACKET:
                while True:
                    value = self._parse_value()
                    if not isinstance(value, Scalar):
                        raise ParseError("Typed-array elements must be scalar values", self.current)
                    values.append(value)
                    if self.current.type is TokenType.RBRACKET:
                        break
                    self._expect(TokenType.COMMA, "Expected ',' or ']' in typed array")
            self._expect(TokenType.RBRACKET, "Expected ']' after typed array")
            return TypedArray(kind, tuple(values))

        values: list[Value] = []
        if self.current.type is TokenType.RBRACKET:
            self._advance()
            return values
        while True:
            value = self._parse_value()
            values.append(value)

            if self.current.type is TokenType.RBRACKET:
                self._advance()
                return values

            if self.current.type is TokenType.COMMA:
                self._advance()
                if self.current.type is TokenType.RBRACKET:
                    self._advance()
                    return values
                continue

            # FTB Quests serializes lists of compounds without commas between
            # adjacent objects. Keep this exception narrow: scalar list items
            # and mixed/ambiguous sequences still require standard commas.
            if isinstance(value, dict) and self.current.type is TokenType.LBRACE:
                continue

            raise ParseError("Expected ',' or ']' in list", self.current)

    def _parse_atom(self) -> Scalar:
        token = self._expect(TokenType.ATOM, "Expected a scalar value")
        parts = [token.value]
        # Colons inside unquoted atoms are common in resource identifiers
        # (for example minecraft:iron_ingot).
        while self.current.type is TokenType.COLON:
            self._advance()
            next_token = self._expect(TokenType.ATOM, "Expected text after ':' in scalar")
            parts.extend((":", next_token.value))
        value = "".join(parts)
        return Scalar(value=value, quoted=False, raw=value)

    def _parse_value(self) -> Value:
        token = self.current
        if token.type is TokenType.LBRACE:
            return self._parse_compound()
        if token.type is TokenType.LBRACKET:
            return self._parse_list()
        if token.type is TokenType.STRING:
            self._advance()
            # raw is not reconstructed from decoded text; it is retained as
            # the token's decoded content plus its quoted marker for consumers.
            return Scalar(value=token.value, quoted=True, raw=token.value)
        if token.type is TokenType.ATOM:
            return self._parse_atom()
        raise ParseError("Expected a value", token)


def parse_snbt(source: str) -> Value:
    """Parse SNBT text into dictionaries, lists, scalars and typed arrays.

    Scalar spellings remain strings to avoid precision loss and type guessing.
    """
    try:
        return Parser(tokenize(source)).parse()
    except LexerError:
        raise
