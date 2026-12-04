import hashlib
import json

import pytest

from ftb_quest_translator.ai_translator import (
    AITranslationError,
    DeepSeekTranslator,
    _prepare_segments,
    _reassemble,
    _validate_batch,
)


def test_validate_batch_requires_exact_keys_and_strings():
    with pytest.raises(AITranslationError, match="Набор ключей"):
        _validate_batch({"@1#part1": "Hello"}, {"@2#part1": "Привет"})

    with pytest.raises(AITranslationError, match="пустой"):
        _validate_batch({"@1#part1": "Hello"}, {"@1#part1": ""})


def test_validate_batch_rejects_tokens_returned_by_model():
    with pytest.raises(AITranslationError, match="служебных маркеров"):
        _validate_batch(
            {"@1#part1": "Hello"},
            {"@1#part1": "Привет [[FTB_FMT:&r]]"},
        )


def test_prepare_segments_and_reassemble_keep_tokens_exactly():
    source = {
        "@1": (
            "Before [[FTB_FMT:&e]]Gold[[FTB_FMT:&r]] after "
            "[[FTB_TAG:{@pagebreak}]]"
        ),
        "@2": "  \\t  ",
    }

    segments, layouts = _prepare_segments(source)

    assert list(segments.values()) == ["Before", "Gold", "after"]
    assert all("[[FTB_" not in value for value in segments.values())
    assert all(value == value.strip() for value in segments.values())

    translated = {
        "@1#part1": "До ",
        "@1#part2": "золото",
        "@1#part3": " после ",
    }
    restored = _reassemble(layouts, translated)

    assert restored["@1"] == (
        "До [[FTB_FMT:&e]]золото[[FTB_FMT:&r]] после "
        "[[FTB_TAG:{@pagebreak}]]"
    )
    assert restored["@2"] == "  \\t  "


class FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload = json.loads(kwargs["messages"][1]["content"].split("\n\n", 1)[1])
        assert all("[[FTB_" not in value for value in payload.values())
        translated = {key: f"RU: {value}" for key, value in payload.items()}
        return type(
            "Response",
            (),
            {
                "choices": [
                    type(
                        "Choice",
                        (),
                        {
                            "message": type(
                                "Message",
                                (),
                                {"content": json.dumps(translated, ensure_ascii=False)},
                            )()
                        },
                    )()
                ]
            },
        )()


class FakeClient:
    def __init__(self):
        self.completions = FakeCompletions()
        self.chat = type("Chat", (), {"completions": self.completions})()


def test_translate_file_batches_plain_fragments_and_restores_tokens(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "translations" / "sample.ru.json"
    source.write_text(
        json.dumps({
            "@1": "One [[FTB_FMT:&e]]Gold[[FTB_FMT:&r]]",
            "@2": "Two",
        }),
        encoding="utf-8",
    )
    client = FakeClient()
    translator = DeepSeekTranslator(
        api_key="test-key", client=client, model="deepseek/test"
    )

    result = translator.translate_file(source, output, batch_size=2)

    assert result == output
    assert json.loads(output.read_text(encoding="utf-8")) == {
        "@1": "RU: One [[FTB_FMT:&e]]RU: Gold[[FTB_FMT:&r]]",
        "@2": "RU: Two",
    }
    assert len(client.completions.calls) == 2
    assert not (output.parent / ".sessions" / "sample.ru.ai.json").exists()


def test_resume_uses_valid_segment_checkpoint(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "translations" / "sample.ru.json"
    raw = json.dumps({
        "@1": "One [[FTB_FMT:&e]]Gold[[FTB_FMT:&r]]",
        "@2": "Two",
    })
    source.write_text(raw, encoding="utf-8")
    session = output.parent / ".sessions" / "sample.ru.ai.json"
    session.parent.mkdir(parents=True)
    session.write_text(
        json.dumps({
            "format_version": 2,
            "source_hash": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "translated_segments": {
                "@1#part1": "Первый ",
                "@1#part2": "золото",
            },
        }),
        encoding="utf-8",
    )
    client = FakeClient()
    translator = DeepSeekTranslator(api_key="test-key", client=client)

    translator.translate_file(source, output, batch_size=1, resume=True)

    result = json.loads(output.read_text(encoding="utf-8"))
    assert result == {
        "@1": "Первый [[FTB_FMT:&e]]золото[[FTB_FMT:&r]]",
        "@2": "RU: Two",
    }
    assert len(client.completions.calls) == 1


def test_token_only_string_does_not_call_api(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "translations" / "sample.ru.json"
    source.write_text(
        json.dumps({"@1": "[[FTB_TAG:{@pagebreak}]]"}),
        encoding="utf-8",
    )
    client = FakeClient()
    translator = DeepSeekTranslator(api_key="test-key", client=client)

    translator.translate_file(source, output)

    assert json.loads(output.read_text(encoding="utf-8")) == {
        "@1": "[[FTB_TAG:{@pagebreak}]]"
    }
    assert client.completions.calls == []


def test_rejects_invalid_batch_size(tmp_path):
    source = tmp_path / "source.json"
    source.write_text('{"@1": "Hello"}', encoding="utf-8")
    translator = DeepSeekTranslator(api_key="test-key", client=FakeClient())

    with pytest.raises(AITranslationError, match="от 1 до 100"):
        translator.translate_file(source, tmp_path / "out.json", batch_size=0)
