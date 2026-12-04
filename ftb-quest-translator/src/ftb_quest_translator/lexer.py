"""Tokenizer for the SNBT-like files used by FTB Quests.

Tokens retain source offsets so higher-level tools can patch only selected
string contents without serializing or reformatting the original document.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    LBRACE = auto()
    RBRACE = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    COLON = auto()
    COMMA = auto()
    SEMICOLON = auto()
    STRING = auto()
    ATOM = auto()
    EOF = auto()


@dataclass(frozen=True, slots=True)
class Token:
    type: TokenType
    value: str
    offset: int
    line: int
    column: int
    end_offset: int
    quote: str | None = None


class LexerError(ValueError):
    """Raised when the input contains an unterminated quoted string."""


class Lexer:
    def __init__(self, source: str) -> None:
        self.source = source
        self.position = 0
        self.line = 1
        self.column = 1

    def _advance(self) -> str:
        char = self.source[self.position]
        self.position += 1
        if char == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return char

    def _skip_trivia(self) -> None:
        while self.position < len(self.source):
            if self.source[self.position].isspace():
                self._advance()
                continue
            if self.source.startswith("//", self.position):
                while self.position < len(self.source) and self.source[self.position] != "\n":
                    self._advance()
                continue
            break

    def _read_string(self) -> Token:
        offset, line, column = self.position, self.line, self.column
        quote = self._advance()
        chars: list[str] = []
        while self.position < len(self.source):
            char = self._advance()
            if char == quote:
                return Token(
                    TokenType.STRING, "".join(chars), offset, line, column,
                    self.position, quote,
                )
            if char == "\\":
                if self.position >= len(self.source):
                    break
                escaped = self._advance()
                if escaped in (quote, "\\"):
                    chars.append(escaped)
                else:
                    chars.extend(("\\", escaped))
            else:
                chars.append(char)
        raise LexerError(f"Unterminated string at line {line}, column {column}")

    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        punctuation = {
            "{": TokenType.LBRACE, "}": TokenType.RBRACE,
            "[": TokenType.LBRACKET, "]": TokenType.RBRACKET,
            ":": TokenType.COLON, ",": TokenType.COMMA,
            ";": TokenType.SEMICOLON,
        }
        while self.position < len(self.source):
            self._skip_trivia()
            if self.position >= len(self.source):
                break
            char = self.source[self.position]
            offset, line, column = self.position, self.line, self.column
            if char in ("'", '"'):
                tokens.append(self._read_string())
            elif char in punctuation:
                self._advance()
                tokens.append(Token(punctuation[char], char, offset, line, column, self.position))
            else:
                chars: list[str] = []
                while self.position < len(self.source):
                    current = self.source[self.position]
                    if current.isspace() or current in "{}[],;:'\"":
                        break
                    if self.source.startswith("//", self.position):
                        break
                    chars.append(self._advance())
                if not chars:
                    raise LexerError(f"Unexpected character {char!r} at line {line}, column {column}")
                tokens.append(Token(
                    TokenType.ATOM, "".join(chars), offset, line, column, self.position,
                ))
        tokens.append(Token(
            TokenType.EOF, "", len(self.source), self.line, self.column, len(self.source),
        ))
        return tokens


def tokenize(source: str) -> list[Token]:
    """Tokenize *source* and return tokens ending with EOF."""
    return Lexer(source).tokenize()
