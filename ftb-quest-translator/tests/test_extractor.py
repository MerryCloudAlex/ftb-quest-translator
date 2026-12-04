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
        "@3": "Create [[FTB_FMT:&e]]one[[FTB_FMT:&r]] machine",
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


def test_extract_protects_parameterized_tags_and_keeps_resource_ids():
    source = '''{
    id: minecraft:example_item
    description: ["Collect {@item minecraft:oak_log}"]
    title: "Quest title"
    tasks: [{title: "Task title"}]
    rewards: [{title: "Reward title"}]
}'''
    template, translations = extract_text(source)

    assert translations == {
        "@1": "Collect [[FTB_TAG:{@item minecraft:oak_log}]]",
        "@2": "Quest title",
        "@3": "Task title",
    }
    assert "id: minecraft:example_item" in template
    assert 'title: "Reward title"' in template
