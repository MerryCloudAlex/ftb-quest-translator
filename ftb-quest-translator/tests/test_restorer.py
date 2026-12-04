import pytest

from ftb_quest_translator.restorer import RestorationError, restore_text


def test_restore_changes_only_placeholder_contents():
    template = '''{
    title: "@1"
    id: "UNCHANGED"
    description: ["@2"]
}'''
    translations = {"@1": "A translated title", "@2": "Create &eone&r machine"}
    restored = restore_text(template, translations)

    assert 'title: "A translated title"' in restored
    assert 'description: ["Create &eone&r machine"]' in restored
    assert 'id: "UNCHANGED"' in restored
    assert restored.count("\n") == template.count("\n")


def test_restore_escapes_quotes_and_backslashes():
    template = '{title: "@1"}'
    restored = restore_text(template, {"@1": 'Say "hello" \\ world'})
    assert restored == '{title: "Say \\"hello\\" \\\\ world"}'


def test_restore_rejects_missing_and_unknown_markers():
    with pytest.raises(RestorationError, match="missing translations"):
        restore_text('{title: "@1"}', {})
    with pytest.raises(RestorationError, match="unknown translation keys"):
        restore_text('{title: "@1"}', {"@1": "Okay", "@2": "Extra"})


def test_restore_rehydrates_protected_tokens():
    template = '{description: ["@1"]}'
    translated = {"@1": "Make [[FTB_FMT:&e]]one[[FTB_FMT:&r]]"}
    assert restore_text(template, translated) == '{description: ["Make &eone&r"]}'


def test_restore_rehydrates_parameterized_tags():
    template = '{description: ["@1"]}'
    translated = {"@1": "Collect [[FTB_TAG:{@item minecraft:oak_log}]]"}
    assert restore_text(template, translated) == '{description: ["Collect {@item minecraft:oak_log}"]}'
