import json

import pytest

from ftb_quest_translator.ai_translator import (
    AITranslationError,
    DeepSeekTranslator,
    _validate_batch,
)


def test_validate_batch_requires_exact_keys_and_strings():
    with pytest.raises(AITranslationError, match="Набор ключей"):
        _validate_batch({"@1": "Hello"}, {"@2": "Привет"})

    with pytest.raises(AITranslationError, match="пустой"):
        _validate_batch({"@1": "Hello"}, {"@1": ""})


def test_validate_batch_preserves_protected_tokens():
    source = {"@1": "Use [[FTB_FMT:&e]]Gold[[FTB_FMT:&r]]"}
    assert _validate_batch(
        source, {"@1": "Используй [[FTB_FMT:&e]]золото[[FTB_FMT:&r]]"}
    ) == {"@1": "Используй [[FTB_FMT:&e]]золото[[FTB_FMT:&r]]"}

    with pytest.raises(AITranslationError, match="маркеры изменены"):
        _validate_batch(source, {"@1": "Используй золото"})


class FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload = json.loads(kwargs["messages"][1]["content"].split("\n\n", 1)[1])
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


def test_translate_file_batches_and_writes_result(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "translations" / "sample.ru.json"
    source.write_text(
        json.dumps({"@1": "One", "@2": "Two", "@3": "Three"}),
        encoding="utf-8",
    )
    client = FakeClient()
    translator = DeepSeekTranslator(
        api_key="test-key", client=client, model="deepseek/test"
    )

    result = translator.translate_file(source, output, batch_size=2)

    assert result == output
    assert json.loads(output.read_text(encoding="utf-8")) == {
        "@1": "RU: One",
        "@2": "RU: Two",
        "@3": "RU: Three",
    }
    assert len(client.completions.calls) == 2
    assert not (output.parent / ".sessions" / "sample.ru.ai.json").exists()


def test_resume_uses_valid_checkpoint(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "translations" / "sample.ru.json"
    source.write_text(json.dumps({"@1": "One", "@2": "Two"}), encoding="utf-8")
    session = output.parent / ".sessions" / "sample.ru.ai.json"
    session.parent.mkdir(parents=True)
    import hashlib

    raw = source.read_text(encoding="utf-8")
    session.write_text(
        json.dumps({
            "source_hash": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "translations": {"@1": "Первый"},
        }),
        encoding="utf-8",
    )
    client = FakeClient()
    translator = DeepSeekTranslator(api_key="test-key", client=client)

    translator.translate_file(source, output, batch_size=1, resume=True)

    result = json.loads(output.read_text(encoding="utf-8"))
    assert result == {"@1": "Первый", "@2": "RU: Two"}
    assert len(client.completions.calls) == 1


def test_rejects_invalid_batch_size(tmp_path):
    source = tmp_path / "source.json"
    source.write_text('{"@1": "Hello"}', encoding="utf-8")
    translator = DeepSeekTranslator(api_key="test-key", client=FakeClient())

    with pytest.raises(AITranslationError, match="от 1 до 100"):
        translator.translate_file(source, tmp_path / "out.json", batch_size=0)
