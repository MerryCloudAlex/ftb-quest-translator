import pytest

from ftb_quest_translator.lexer import LexerError, TokenType, tokenize


def test_tokenize_strings_and_punctuation():
    tokens = tokenize('{name: "hello", count: 3}')
    assert [token.type for token in tokens] == [
        TokenType.LBRACE, TokenType.ATOM, TokenType.COLON, TokenType.STRING,
        TokenType.COMMA, TokenType.ATOM, TokenType.COLON, TokenType.ATOM,
        TokenType.RBRACE, TokenType.EOF,
    ]


def test_comment_is_skipped():
    tokens = tokenize('{a: 1 // comment\n, b: 2}')
    assert [token.value for token in tokens if token.type is TokenType.ATOM] == ["a", "1", "b", "2"]


def test_unterminated_string_has_location():
    # The opening quote is at column 3: '{' (1), space (2), '"' (3).
    with pytest.raises(LexerError, match="line 1, column 3"):
        tokenize('{ "oops}')
