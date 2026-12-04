from ftb_quest_translator.extractor import extract_text


def test_extract_only_allowlisted_fields_and_keep_layout():
    source = '''{
    title: "Quest title"
    id: "DO_NOT_TOUCH"
    description: [
        "First paragraph"
        ""
        "Create &eone&r machine"
        "{@pagebreak}"
    ]
    rewards: [{title: "Not player text"}]
}'''
    template, translations = extract_text(source)

    assert translations == {
        "@1": "Quest title",
        "@2": "First paragraph",
        "@3": "Create ⟦FMT:&e⟧one⟦FMT:&r⟧ machine",
    }
    assert 'title: "@1"' in template
    assert '"DO_NOT_TOUCH"' in template
    assert '""' in template
    assert '"{@pagebreak}"' in template
    assert 'title: "Not player text"' in template


def test_extract_root_subtitle_list_and_nested_task_title():
    source = '''{
    subtitle: ["Chapter subtitle"]
    tasks: [{
        title: "Task title"
    }]
}'''
    _, translations = extract_text(source)
    assert translations == {
        "@1": "Chapter subtitle",
        "@2": "Task title",
    }


def test_empty_description_entries_are_not_extracted():
    template, translations = extract_text('{description: ["", "Text"]}')
    assert translations == {"@1": "Text"}
    assert '""' in template
