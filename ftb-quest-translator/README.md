# FTB Quest Translator

A small CLI tool for extracting and restoring player-facing text in FTB Quests
SNBT files. It patches only the contents of selected quoted strings and never
rebuilds or serializes the SNBT document.

## What is translated

The initial allowlist is deliberately small:

- title
- subtitle
- description

Nested task titles and list-based chapter subtitles are supported. Empty
description entries and standalone {@pagebreak} entries remain untouched.
Technical fields such as IDs, dependencies, item data, rewards and coordinates
are not extracted.

Minecraft formatting codes such as &e and &r, plus inline tags such as
{@item minecraft:oak_log}, are represented by protected tokens in the JSON
file, for example [[FTB_FMT:&e]] and
[[FTB_TAG:{@item minecraft:oak_log}]]. Do not remove, edit or reorder these
tokens. The manager validates them before accepting a translation.

## Requirements

Python 3.10 or newer.

## Install

From the project directory:

    py -m venv .venv
    .venv\Scripts\python.exe -m pip install -e ".[dev]"

If the virtual environment already exists, reinstall after pulling changes:

    .venv\Scripts\python.exe -m pip install -e .

## Interactive translation manager

Start the manager:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli manage

You can also open a file immediately:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli manage ore_generation.snbt

At the ftbqt> prompt, type help for the full guided workflow. The usual
sequence is:

1. open ore_generation.snbt — open a source file. If it is in input/,
   its filename alone is enough.
2. show @1 — inspect an original string and its current translation.
3. set @1 — enter or replace one translation.
4. next — jump to the next untranslated entry.
5. paste — paste a complete translated JSON object. Finish the paste by
   entering a single dot (.) on a line by itself.
6. status — inspect translation progress.
7. save — validate and write the translated JSON and restored SNBT.
8. exit — leave the manager.

Available commands:

| Command | Description |
| --- | --- |
| open <file.snbt> | Extract translatable strings from a source file |
| show [@N] | Show the original and current translation |
| set @N | Enter or replace one translation |
| next | Show the next untranslated entry |
| list | List entries and translation status |
| status | Show translation progress |
| paste | Paste a complete translation JSON object |
| save | Validate and write both output files |
| help | Show the guided help |
| exit | Exit; the recovery session remains available |

Every accepted edit is checkpointed automatically in
translations/.sessions/. If the manager is closed unexpectedly, open the
same unchanged source file again and the previous work will be restored.
Temporary session files are excluded from Git.

The save command requires every extracted entry to be marked as translated.
It validates the exact marker keys and the order and contents of protected
formatting/tag tokens before writing anything. Successful output is written to:

- translations/<name>.ru.json — translated strings.
- output/<name>.ru.snbt — restored SNBT file.

The original source file is never overwritten.

## Manual extract and restore

The original commands remain available.

Extract:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli extract input\quests.snbt -o extracted

Restore:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli restore ^
        extracted\quests.template.snbt ^
        translations\quests.ru.json ^
        -o output\quests.ru.snbt

## Run tests

    .venv\Scripts\python.exe -m pytest -v

## Project layout

- src/ftb_quest_translator/lexer.py — tokenization with source offsets.
- src/ftb_quest_translator/extractor.py — structural scan and text extraction.
- src/ftb_quest_translator/restorer.py — marker validation and restoration.
- src/ftb_quest_translator/manager.py — interactive translation workflow.
- src/ftb_quest_translator/cli.py — command-line entry point.
- tests/ — automated tests.

## Safety model and current limitations

The scanner understands nested compounds and lists, including FTB's common
comma-less compound/list formatting, and retains the original source text.
It is not a general-purpose SNBT validator. Test generated output against a
copy of the target modpack's quest file before using it in a world.

The first version protects common Minecraft formatting codes and inline tags.
Add new translatable field names only after confirming their meaning in real
FTB Quests files.
