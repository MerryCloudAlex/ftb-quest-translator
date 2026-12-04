"Command-line interface for extracting, translating and restoring FTB Quest text."
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .ai_translator import AITranslationError, DeepSeekTranslator
from .extractor import ExtractionError, extract_file
from .lexer import LexerError
from .manager import TranslationManager
from .restorer import RestorationError, restore_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ftb-quest-translator",
        description="Extract, translate and restore player-facing text in FTB Quests SNBT files.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    extract = commands.add_parser("extract", help="Create a marker template and translation JSON")
    extract.add_argument("file", type=Path, help="Source SNBT file")
    extract.add_argument("-o", "--output-dir", type=Path, help="Output directory")

    translate = commands.add_parser("translate", help="Translate extracted JSON through DeepSeek")
    translate.add_argument("file", type=Path, help="Extracted marker-to-text JSON")
    translate.add_argument("-o", "--output", type=Path, help="Translated JSON output path")
    translate.add_argument("--batch-size", type=int, default=15, help="Strings per API request (1-100)")
    translate.add_argument("--no-resume", action="store_true", help="Ignore an existing checkpoint")

    restore = commands.add_parser("restore", help="Restore translations into an SNBT template")
    restore.add_argument("template", type=Path, help="Extracted template SNBT")
    restore.add_argument("translations", type=Path, help="Translated JSON file")
    restore.add_argument("-o", "--output", type=Path, required=True, help="Output SNBT path")

    manage = commands.add_parser("manage", help="Start the interactive translation manager")
    manage.add_argument("file", nargs="?", help="Optional SNBT file to open immediately")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "extract":
            template, translations = extract_file(args.file, args.output_dir)
            print(f"Template: {template}")
            print(f"Translations: {translations}")
        elif args.command == "translate":
            output_stem = args.file.stem.removesuffix(".translation")
            output = args.output or Path("translations") / f"{output_stem}.ru.json"
            translator = DeepSeekTranslator()
            print(f"Модель: {translator.model}")
            print(f"Входной файл: {args.file}")
            result = translator.translate_file(
                args.file, output, batch_size=args.batch_size,
                resume=not args.no_resume,
            )
            print(f"Перевод сохранён: {result}")
        elif args.command == "restore":
            output = restore_file(args.template, args.translations, args.output)
            print(f"Restored file: {output}")
        else:
            return TranslationManager().run(args.file)
    except (
        OSError, UnicodeError, LexerError, ExtractionError,
        RestorationError, AITranslationError, ValueError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
