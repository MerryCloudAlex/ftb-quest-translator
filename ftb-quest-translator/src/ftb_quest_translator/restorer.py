"""Restore translated text into an extracted SNBT template."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .extractor import _escape_snbt_content
from .lexer import TokenType, tokenize


_PROTECTED = re.compile(r"\[\[FTB_(?:FMT|TAG):(.*?)\]\]")


class RestorationError(ValueError):
    """Raised when template markers and translation keys do not match."""


def restore_text(template: str, translations: dict[str, str]) -> str:
    """Replace quoted @N placeholders while retaining all other source text."""
    tokens = tokenize(template)
    markers: dict[str, tuple[int, int, str]] = {}
    for token in tokens:
        if token.type is TokenType.STRING and token.value.startswith("@"):
            if token.value[1:].isdigit():
                marker = token.value
                if marker in markers:
                    raise RestorationError(f"Duplicate marker in template: {marker}")
                markers[marker] = (token.offset + 1, token.end_offset - 1, token.quote or '"')

    expected, supplied = set(markers), set(translations)
    missing = sorted(expected - supplied, key=lambda x: int(x[1:]))
    extra = sorted(supplied - expected, key=lambda x: (not x[1:].isdigit(), int(x[1:]) if x[1:].isdigit() else x))
    if missing or extra:
        details = []
        if missing:
            details.append("missing translations: " + ", ".join(missing))
        if extra:
            details.append("unknown translation keys: " + ", ".join(extra))
        raise RestorationError("; ".join(details))

    result = template
    for marker, (start, end, quote) in sorted(
        markers.items(), key=lambda item: item[1][0], reverse=True
    ):
        value = translations[marker]
        if not isinstance(value, str):
            raise RestorationError(f"Translation for {marker} must be a string")
        value = _PROTECTED.sub(lambda match: match.group(1), value)
        result = result[:start] + _escape_snbt_content(value, quote) + result[end:]
    return result


def restore_file(template_path: Path, translation_path: Path, output_path: Path) -> Path:
    template_path = Path(template_path)
    translation_path = Path(translation_path)
    output_path = Path(output_path)
    template = template_path.read_text(encoding="utf-8-sig")
    translations = json.loads(translation_path.read_text(encoding="utf-8-sig"))
    if not isinstance(translations, dict):
        raise RestorationError("Translation JSON root must be an object")
    restored = restore_text(template, translations)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(restored, encoding="utf-8")
    return output_path
