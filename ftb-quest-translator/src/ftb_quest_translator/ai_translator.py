"""Translate extracted FTB Quest strings through DeepSeek without exposing formatting tokens."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

# These tokens are created by extractor.protect_formatting(). They are kept
# entirely outside the text sent to the model and restored by this module.
_PROTECTED_TOKEN = re.compile(r"\[\[FTB_(?:FMT|TAG):.*?\]\]")


class AITranslationError(ValueError):
    """Raised when API output cannot be safely accepted as translations."""


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _validate_batch(
    originals: dict[str, str], translated: Any
) -> dict[str, str]:
    """Validate a batch of plain-text fragments returned by the model."""
    if not isinstance(translated, dict):
        raise AITranslationError("Ответ модели должен быть JSON-объектом.")

    expected_keys = set(originals)
    received_keys = set(translated)
    missing = sorted(expected_keys - received_keys)
    extra = sorted(received_keys - expected_keys)
    if missing or extra:
        details = []
        if missing:
            details.append("отсутствуют ключи: " + ", ".join(missing))
        if extra:
            details.append("лишние ключи: " + ", ".join(extra))
        raise AITranslationError("Набор ключей ответа не совпадает: " + "; ".join(details))

    validated: dict[str, str] = {}
    for segment_id in originals:
        value = translated[segment_id]
        if not isinstance(value, str) or not value.strip():
            raise AITranslationError(
                f"{segment_id}: модель вернула пустой или нестроковый перевод."
            )
        if _PROTECTED_TOKEN.search(value):
            raise AITranslationError(
                f"{segment_id}: модель вернула защищённый маркер, "
                "хотя в запросе были только текстовые фрагменты."
            )
        validated[segment_id] = value
    return validated


def _prepare_segments(
    originals: dict[str, str],
) -> tuple[dict[str, str], dict[str, list[tuple[str, str]]]]:
    """Separate translatable text fragments from protected tokens.

    The layout stores ("text", segment_id), ("token", exact_token), or
    ("literal", exact_whitespace). Tokens and boundary whitespace never enter
    an API request, so the model cannot alter their contents or positions.
    """
    segments: dict[str, str] = {}
    layouts: dict[str, list[tuple[str, str]]] = {}

    for marker, original in originals.items():
        layout: list[tuple[str, str]] = []
        part_number = 1

        def append_text_chunk(chunk: str) -> None:
            nonlocal part_number
            if not chunk:
                return
            if not chunk.strip():
                layout.append(("literal", chunk))
                return

            leading_length = len(chunk) - len(chunk.lstrip())
            trailing_length = len(chunk) - len(chunk.rstrip())
            core_end = len(chunk) - trailing_length if trailing_length else len(chunk)
            core = chunk[leading_length:core_end]

            if leading_length:
                layout.append(("literal", chunk[:leading_length]))
            if core:
                segment_id = f"{marker}#part{part_number}"
                segments[segment_id] = core
                layout.append(("text", segment_id))
                part_number += 1
            if trailing_length:
                layout.append(("literal", chunk[core_end:]))

        cursor = 0
        for match in _PROTECTED_TOKEN.finditer(original):
            append_text_chunk(original[cursor:match.start()])
            layout.append(("token", match.group(0)))
            cursor = match.end()

        append_text_chunk(original[cursor:])
        layouts[marker] = layout

    return segments, layouts


def _reassemble(
    layouts: dict[str, list[tuple[str, str]]],
    translated_segments: dict[str, str],
) -> dict[str, str]:
    """Rebuild complete strings, inserting every protected token verbatim."""
    result: dict[str, str] = {}
    for marker, layout in layouts.items():
        pieces: list[str] = []
        for kind, value in layout:
            if kind in {"token", "literal"}:
                pieces.append(value)
            else:
                try:
                    pieces.append(translated_segments[value])
                except KeyError as exc:
                    raise AITranslationError(
                        f"{marker}: отсутствует перевод фрагмента {value}."
                    ) from exc
        result[marker] = "".join(pieces)
    return result


def _system_prompt() -> str:
    return """Ты профессиональный локализатор Minecraft-модпаков, специализируешься на FTB Quests и GregTech.
Переводи предоставленные текстовые фрагменты с английского на естественный русский язык.

Правила:
- Верни только JSON-объект с теми же ключами и строковыми значениями.
- Не добавляй пояснений, Markdown или текста вне JSON.
- Не пропускай, не переименовывай и не объединяй ключи.
- На входе только обычный текст: форматирующие коды и специальные теги уже
  извлечены программой. Не добавляй собственные служебные маркеры.
- Некоторые фрагменты могут быть частью предложения до или после форматирования.
  Переводи их естественно, не добавляя отсутствующий контекст.
- Сохраняй технические сокращения и обозначения: EU, LV, MV, HV, EV, IV,
  LuV, ZPM, AE2, GTCEu, GCYM, EBF.
- Терминология: multiblock — мультиблок; recipe — рецепт; steam — пар;
  voltage — напряжение; energy — энергия; power — мощность;
  maintenance hatch — люк обслуживания; energy hatch — энергетический люк;
  input/output bus — входная/выходная шина; muffler hatch — выхлопной люк;
  cleanroom — чистая комната; overclocking — разгон; rotor — ротор;
  turbine — турбина; byproduct — побочный продукт; dust — пыль;
  crushed ore — дроблёная руда.
- Имена минералов и игровых измерений передавай общепринятыми русскими названиями.
- Сохраняй числа, координаты, формулы, единицы измерения и игровые идентификаторы.
- Не выдумывай факты и не добавляй информацию, которой нет в оригинале.
- Сохраняй исходный тон, включая шутки и разговорные формулировки."""


class DeepSeekTranslator:
    """Translate extracted JSON while preserving formatting outside the API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        client: Any | None = None,
    ) -> None:
        project_root = Path.cwd()
        load_dotenv(project_root / ".env")
        self.api_key = api_key or os.getenv("AI_API_KEY")
        self.base_url = base_url or os.getenv("AI_BASE_URL", "https://api.proxyapi.ru/v1")
        self.model = model or os.getenv("AI_MODEL", "deepseek/deepseek-v4.1-flash")
        if client is not None:
            self.client = client
        else:
            if not self.api_key:
                raise AITranslationError(
                    "Не найден AI_API_KEY. Проверь локальный файл .env."
                )
            self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _translate_batch(self, batch: dict[str, str]) -> dict[str, str]:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _system_prompt()},
                {
                    "role": "user",
                    "content": (
                        "Переведи значения JSON на русский язык. "
                        "Верни JSON с теми же ключами. Все значения — обычные "
                        "текстовые фрагменты, в них нет служебных маркеров.\n\n"
                        + json.dumps(batch, ensure_ascii=False)
                    ),
                },
            ],
        )
        content = response.choices[0].message.content
        if not content:
            raise AITranslationError("Модель вернула пустой ответ.")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise AITranslationError(f"Модель вернула некорректный JSON: {exc}") from exc
        return _validate_batch(batch, parsed)

    def translate_file(
        self,
        input_path: Path,
        output_path: Path,
        *,
        batch_size: int = 15,
        resume: bool = True,
    ) -> Path:
        input_path = Path(input_path)
        output_path = Path(output_path)
        if not input_path.is_file():
            raise AITranslationError(f"Входной файл не найден: {input_path}")
        if batch_size < 1 or batch_size > 100:
            raise AITranslationError("Размер пакета должен быть от 1 до 100.")

        raw = input_path.read_text(encoding="utf-8-sig")
        originals = json.loads(raw)
        if not isinstance(originals, dict) or not originals:
            raise AITranslationError("Входной JSON должен быть непустым объектом.")
        for marker, value in originals.items():
            if not isinstance(marker, str) or not re.fullmatch(r"@\d+", marker):
                raise AITranslationError(f"Некорректный маркер: {marker!r}")
            if not isinstance(value, str):
                raise AITranslationError(f"{marker}: исходное значение должно быть строкой.")

        source_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        segments, layouts = _prepare_segments(originals)
        session_path = output_path.parent / ".sessions" / f"{output_path.stem}.ai.json"
        translated_segments: dict[str, str] = {}

        # Checkpoints from the previous format stored complete strings with
        # formatting placeholders. Only version 2 segment checkpoints are safe
        # to resume; older checkpoints are ignored and rebuilt from the source.
        if resume and session_path.exists():
            try:
                session = json.loads(session_path.read_text(encoding="utf-8"))
                saved = session.get("translated_segments", {})
                if (
                    session.get("format_version") == 2
                    and session.get("source_hash") == source_hash
                    and isinstance(saved, dict)
                    and set(saved) <= set(segments)
                ):
                    if saved:
                        translated_segments.update(
                            _validate_batch(
                                {key: segments[key] for key in saved}, saved
                            )
                        )
            except (OSError, json.JSONDecodeError, AttributeError, AITranslationError):
                translated_segments = {}

        pending = [key for key in segments if key not in translated_segments]
        batches = [
            pending[index:index + batch_size]
            for index in range(0, len(pending), batch_size)
        ]

        def completed_originals() -> int:
            count = 0
            for layout in layouts.values():
                required = [
                    value for kind, value in layout if kind == "text"
                ]
                if all(segment_id in translated_segments for segment_id in required):
                    count += 1
            return count

        # Strings made only of protected tokens need no API call.
        completed = completed_originals()
        if not batches and not segments:
            print(f"Переведено: {completed}/{len(originals)} (текстовых фрагментов нет)")

        for number, keys in enumerate(batches, start=1):
            batch = {key: segments[key] for key in keys}
            result = self._translate_batch(batch)
            translated_segments.update(result)
            checkpoint = {
                "format_version": 2,
                "source_file": str(input_path),
                "source_hash": source_hash,
                "model": self.model,
                "translated_segments": translated_segments,
            }
            _atomic_write(
                session_path,
                json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n",
            )
            completed = completed_originals()
            print(
                f"Пакет {number}/{len(batches)} обработан. "
                f"Переведено строк: {completed}/{len(originals)}"
            )

        final = _reassemble(layouts, translated_segments)
        if set(final) != set(originals):
            raise AITranslationError("Внутренняя ошибка: переведены не все записи.")
        _atomic_write(
            output_path,
            json.dumps(final, ensure_ascii=False, indent=2) + "\n",
        )
        if session_path.exists():
            session_path.unlink()
        return output_path
