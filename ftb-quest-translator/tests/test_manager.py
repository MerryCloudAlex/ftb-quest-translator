import json

import pytest

from ftb_quest_translator.manager import ManagerError, TranslationManager


def make_manager(tmp_path, source_text):
    source = tmp_path / "input" / "sample.snbt"
    source.parent.mkdir()
    source.write_text(source_text, encoding="utf-8")
    messages = []
    manager = TranslationManager(
        tmp_path, input_fn=lambda prompt: "", output_fn=messages.append
    )
    manager.open_file("sample.snbt")
    return manager, source, messages


def test_set_checkpoints_and_save_creates_both_outputs(tmp_path):
    manager, source, _ = make_manager(
        tmp_path, '{title: "Hello" description: ["Make &eone&r machine"]}'
    )
    manager.set_translation("@1", "Привет")
    manager.set_translation(
        "@2", "Сделай [[FTB_FMT:&e]]одну[[FTB_FMT:&r]] машину"
    )

    translation_path, output_path = manager.save()

    assert json.loads(translation_path.read_text(encoding="utf-8")) == {
        "@1": "Привет",
        "@2": "Сделай [[FTB_FMT:&e]]одну[[FTB_FMT:&r]] машину",
    }
    restored = output_path.read_text(encoding="utf-8")
    assert 'title: "Привет"' in restored
    assert 'description: ["Сделай &eодну&r машину"]' in restored
    assert source.read_text(encoding="utf-8") == (
        '{title: "Hello" description: ["Make &eone&r machine"]}'
    )


def test_save_refuses_untranslated_entries(tmp_path):
    manager, _, _ = make_manager(tmp_path, '{title: "One" subtitle: "Two"}')
    manager.set_translation("@1", "Первое")
    with pytest.raises(ManagerError, match="не переведено"):
        manager.save()


def test_format_tokens_must_be_preserved_exactly(tmp_path):
    manager, _, _ = make_manager(tmp_path, '{description: ["Use &eGold&r"]}')
    with pytest.raises(ManagerError, match="защищённые маркеры изменены"):
        manager.set_translation("@1", "Используй Gold")


def test_paste_requires_exact_keys_and_valid_tokens(tmp_path):
    manager, _, _ = make_manager(tmp_path, '{title: "One" subtitle: "Two"}')
    with pytest.raises(ManagerError, match="Набор ключей"):
        manager.paste_json('{"@1": "Один"}')

    manager.paste_json('{"@1": "Один", "@2": "Два"}')
    assert manager.edited == {"@1", "@2"}


def test_session_is_restored_for_same_source(tmp_path):
    manager, _, _ = make_manager(tmp_path, '{title: "Hello"}')
    manager.set_translation("@1", "Привет")

    second = TranslationManager(
        tmp_path, input_fn=lambda prompt: "", output_fn=lambda _: None
    )
    second.open_file("sample.snbt")

    assert second.translations["@1"] == "Привет"
    assert second.edited == {"@1"}


def test_changed_source_does_not_load_old_session(tmp_path):
    manager, source, _ = make_manager(tmp_path, '{title: "Hello"}')
    manager.set_translation("@1", "Привет")
    source.write_text('{title: "Goodbye"}', encoding="utf-8")

    second = TranslationManager(
        tmp_path, input_fn=lambda prompt: "", output_fn=lambda _: None
    )
    second.open_file("sample.snbt")

    assert second.translations["@1"] == "Goodbye"
    assert second.edited == set()


def test_next_starts_with_first_untranslated_entry(tmp_path):
    manager, _, messages = make_manager(tmp_path, '{title: "First" subtitle: "Second"}')
    manager.next_untranslated()
    assert any("@1 [не переведено]" in message for message in messages)
