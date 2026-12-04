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
tokens. The AI translator separates ordinary text fragments from protected
tokens before calling the API. Only ordinary text is sent to the model; the
program restores every token in its exact original position after translation.

## Requirements

Python 3.10 or newer.

## Install

From the project directory:

    py -m venv .venv
    .venv\Scripts\python.exe -m pip install -e ".[dev]"

If the virtual environment already exists, reinstall after pulling changes:

    .venv\Scripts\python.exe -m pip install -e ".[dev]"

## Configure DeepSeek API through ProxyAPI

Create a local .env file in the project root. Never commit this file:

    AI_API_KEY=your_proxyapi_key
    AI_BASE_URL=https://api.proxyapi.ru/v1
    AI_MODEL=deepseek/deepseek-v4.1-flash

The repository .gitignore excludes .env files. Keep the API key private;
do not paste it into issues, chat messages, source files or commits.

## Automatic translation with DeepSeek

First extract strings from an SNBT file:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli extract input\quests.snbt -o extracted

Translate the extracted JSON:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli translate extracted\quests.translation.json

By default, the translated JSON is written to
translations/<input-name>.ru.json. The API processes up to 15 text fragments
per request (a single source string may contain several fragments separated
by formatting tokens). Change the batch size or output path if needed:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli translate extracted\quests.translation.json --batch-size 10 -o translations\quests.ru.json

Successful batches are checkpointed in translations/.sessions/. If the
process is interrupted, run the same command again to continue with the
remaining strings. Use --no-resume to ignore the checkpoint and start over.

The translator validates the exact fragment key set and non-empty responses.
Protected formatting/tag tokens never enter the API request: they are kept in
a local layout and reinserted programmatically, preserving their exact order
and positions. Successful fragment batches are checkpointed in a versioned
session file. API calls incur charges on the ProxyAPI balance.

After reviewing the translated JSON, restore it into the extracted SNBT
template:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli restore extracted\quests.template.snbt translations\quests.ru.json -o output\quests.ru.snbt

The original SNBT file is never overwritten. AI translation is a draft:
structural validation cannot guarantee that every game term or sentence is
linguistically correct, so review the result before using it in a modpack.

## Short commands on Windows

A small `qft.cmd` helper is included for Windows users. Run these commands
from the project directory; the helper locates the virtual environment in
either the project folder or its parent folder, so activation is not needed:

    .\qft.cmd extract quests
    .\qft.cmd translate quests
    .\qft.cmd restore quests

Replace `quests` with the source file name in `input/`. The `.snbt`
extension is optional. The commands use the standard `extracted/`,
`translations/` and `output/` directories. The translate command makes
paid API requests through ProxyAPI; extract and restore do not.

## Interactive translation manager

Start the manager:

    .venv\Scripts\python.exe -m ftb_quest_translator.cli manage

At the ftbqt> prompt, type help for the guided workflow. The usual sequence
is open, show, set or paste, status, save, and exit. The manager writes
translations/<name>.ru.json and output/<name>.ru.snbt without overwriting
the original source file.

## Run tests

    .venv\Scripts\python.exe -m pytest -v

## Project layout

- src/ftb_quest_translator/lexer.py — tokenization with source offsets.
- src/ftb_quest_translator/extractor.py — structural scan and text extraction.
- src/ftb_quest_translator/restorer.py — marker validation and restoration.
- src/ftb_quest_translator/ai_translator.py — DeepSeek API translation and checkpoints.
- src/ftb_quest_translator/manager.py — interactive translation workflow.
- src/ftb_quest_translator/cli.py — command-line entry point.
- tests/ — automated tests.

## Safety model and current limitations

The scanner understands nested compounds and lists, including FTB's common
comma-less compound/list formatting, and retains the original source text.
It is not a general-purpose SNBT validator. Test generated output against a
copy of the target modpack's quest file before using it in a world.
