# FTB Quest Translator

A small, testable toolkit for extracting and restoring player-facing text in
FTB Quests SNBT files without changing quest IDs or technical metadata.

## Current status

The first milestone is a structural SNBT parser. It supports compounds,
lists, quoted strings, unquoted scalar values, resource identifiers such as
`minecraft:iron_ingot`, typed arrays (`[B;...]`, `[I;...]`, `[L;...]`),
trailing commas and `//` comments.

Scalar values are intentionally kept as strings. This avoids changing numeric
suffixes, large IDs, booleans or resource identifiers through automatic type
conversion. This parser builds an in-memory representation; it does not yet
rewrite or serialize source files.

## Setup

Python 3.10 or newer is required.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## Run tests

```powershell
python -m pytest -v
```

## Package layout

- `src/ftb_quest_translator/lexer.py` — tokenization.
- `src/ftb_quest_translator/parser.py` — recursive-descent parser.
- `tests/` — parser and lexer tests.

Extraction, stable translation IDs, protected formatting and restoration
will be implemented in later milestones after the parser is checked against
real quest files from the target modpack.
