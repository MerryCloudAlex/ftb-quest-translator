"""Command-line entry point for inspecting SNBT files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .lexer import LexerError
from .parser import ParseError, Scalar, TypedArray, parse_snbt


def _to_json(value: Any) -> Any:
    if isinstance(value, Scalar):
        return {"type": "scalar", "value": value.value, "quoted": value.quoted}
    if isinstance(value, TypedArray):
        return {
            "type": "typed_array",
            "element_type": value.element_type,
            "values": [_to_json(item) for item in value.values],
        }
    if isinstance(value, dict):
        return {key: _to_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_to_json(item) for item in value]
    raise TypeError(f"Unsupported parsed value: {type(value).__name__}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ftb-quest-translator",
        description="Parse and inspect an FTB Quests SNBT file.",
    )
    parser.add_argument("file", type=Path, help="Path to an SNBT file")
    parser.add_argument(
        "--compact", action="store_true",
        help="Print compact JSON instead of indented JSON",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        source = args.file.read_text(encoding="utf-8-sig")
        parsed = parse_snbt(source)
    except OSError as exc:
        print(f"Cannot read {args.file}: {exc}", file=sys.stderr)
        return 2
    except (LexerError, ParseError) as exc:
        print(f"Invalid SNBT in {args.file}: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(
        _to_json(parsed),
        ensure_ascii=False,
        indent=None if args.compact else 2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
