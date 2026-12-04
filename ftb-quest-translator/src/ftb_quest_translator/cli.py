"""Command-line interface for extracting and restoring FTB Quests text."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .extractor import ExtractionError, extract_file
from .lexer import LexerError
from .restorer import RestorationError, restore_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ftb-quest-translator",
        description="Extract and restore player-facing text in FTB Quests SNBT files.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    extract = commands.add_parser("extract", help="Create a marker template and translation JSON")
    extract.add_argument("file", type=Path, help="Source SNBT file")
    extract.add_argument("-o", "--output-dir", type=Path, help="Output directory")

    restore = commands.add_parser("restore", help="Restore translations into an SNBT template")
    restore.add_argument("template", type=Path, help="Extracted template SNBT")
    restore.add_argument("translations", type=Path, help="Translated JSON file")
    restore.add_argument("-o", "--output", type=Path, required=True, help="Output SNBT path")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "extract":
            template, translations = extract_file(args.file, args.output_dir)
            print(f"Template: {template}")
            print(f"Translations: {translations}")
        else:
            output = restore_file(args.template, args.translations, args.output)
            print(f"Restored file: {output}")
    except (OSError, UnicodeError, LexerError, ExtractionError, RestorationError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
