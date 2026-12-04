# FTB Quest Translator

A small CLI tool for extracting and restoring player-facing text in FTB Quests
SNBT files. The tool patches only the contents of selected quoted strings:
it does not rebuild or serialize the SNBT document.

## What is translated

The initial allowlist is deliberately small:

- `title`
- `subtitle`
- `description`

Nested task titles and list-based chapter subtitles are supported. Empty
description entries and standalone `{@pagebreak}` entries remain untouched.
Technical fields such as IDs, dependencies, item data, rewards and coordinates
are not extracted.

Minecraft formatting codes such as `&e` and `&r`, plus inline tags such as
`{@item minecraft:oak_log}`, are represented by ASCII protected tokens in
the JSON file, for example `[[FTB_FMT:&e]]` and
`[[FTB_TAG:{@item minecraft:oak_log}]]`. Do not remove or edit these tokens.
They are restored to their original form when the translated file is rebuilt.

## Requirements

Python 3.10 or newer.

## Install

From the repository root:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

If the virtual environment already exists, reinstall after pulling changes:

```powershell
.venv\Scripts\python.exe -m pip install -e .
```

## Extract text

```powershell
ftb-quest-translator extract path\to\quests.snbt
```

Or run the module directly:

```powershell
.venv\Scripts\python.exe -m ftb_quest_translator.cli extract path\to\quests.snbt
```

The command creates two files beside the source:

- `quests.template.snbt` — the original SNBT structure with translatable
  string contents replaced by markers such as `@1`.
- `quests.translation.json` — a JSON object mapping each marker to its
  original text. Translate the values but keep every key and protected token.

An alternative output directory can be selected with `-o` / `--output-dir`.

## Restore translated text

```powershell
ftb-quest-translator restore quests.template.snbt quests.translation.json -o quests.translated.snbt
```

Restoration checks that every marker in the template has exactly one matching
translation key and rejects missing or unexpected keys. It changes only the
quoted marker contents. The original source file is never overwritten.

## Run tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

## Project layout

- `src/ftb_quest_translator/lexer.py` — tokenization with source offsets.
- `src/ftb_quest_translator/extractor.py` — structural scan and text extraction.
- `src/ftb_quest_translator/restorer.py` — marker validation and restoration.
- `src/ftb_quest_translator/cli.py` — command-line interface.
- `tests/` — lexer, parser, extraction and restoration tests.

## Safety model and current limitations

The scanner understands nested compounds and lists, including FTB's common
comma-less compound/list formatting, and retains the original source text.
It is not a general-purpose SNBT validator. Test it against a copy of the
target modpack's quest file before using generated output in a world.

The first version protects common Minecraft formatting codes (`&0`–`&f`,
style codes and reset) and inline SNBT tags. Add new translatable field names
only after confirming their meaning in real FTB Quests files.
