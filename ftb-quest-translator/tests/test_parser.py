import pytest

from ftb_quest_translator.parser import ParseError, Scalar, TypedArray, parse_snbt


def test_parse_nested_ftb_quest_like_document():
    data = parse_snbt('''{
        title: "First steps",
        id: "0012AB",
        item: "minecraft:iron_ingot",
        description: ["Line one", "Line two"],
        rewards: [{type: item, count: 4}],
        enabled: true
    }''')
    assert data["title"] == Scalar("First steps", True, "First steps")
    assert data["id"].value == "0012AB"
    assert data["item"].value == "minecraft:iron_ingot"
    assert data["description"][1].value == "Line two"
    assert data["rewards"][0]["count"].value == "4"
    assert data["enabled"].value == "true"


def test_parse_typed_array():
    result = parse_snbt("{pos: [I; 1, 2, 3]}")
    assert result["pos"] == TypedArray("I", (
        Scalar("1", False, "1"),
        Scalar("2", False, "2"),
        Scalar("3", False, "3"),
    ))


def test_empty_and_trailing_comma_containers():
    assert parse_snbt("{}") == {}
    assert parse_snbt("[]") == []
    assert parse_snbt("{a: 1,}")["a"].value == "1"
    assert parse_snbt("[1, 2,]")[1].value == "2"


@pytest.mark.parametrize("source", ["{a 1}", "{a: 1", "[1, 2", "{a: 1} extra"])
def test_invalid_syntax_raises_parse_error(source):
    with pytest.raises(ParseError):
        parse_snbt(source)


def test_duplicate_keys_are_rejected():
    with pytest.raises(ParseError, match="Duplicate compound key"):
        parse_snbt("{a: 1, a: 2}")
