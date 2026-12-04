"""Translate extracted FTB Quest strings through the DeepSeek API via ProxyAPI."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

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
    if not isinstance(translated, dict):
        raise AITranslationError("Ответ модели должен быть JSON-объектом.")

    expected_keys = set(originals)
    received_keys = set(translated)
    missing = sorted(expected_keys - received_keys, key=lambda key: int(key[1:]))
    extra = sorted(received_keys - expected_keys)
    if missing or extra:
        details = []
        if missing:
            details.append("отсутствуют ключи: " + ", ".join(missing))
        if extra:
            details.append("лишние ключи: " + ", ".join(extra))
        raise AITranslationError("Набор ключей ответа не совпадает: " + "; ".join(details))

    validated: dict[str, str] = {}
    for marker, original in originals.items():
        value = translated[marker]
        if not isinstance(value, str) or not value.strip():
            raise AITranslationError(f"{marker}: модель вернула пустой или нестроковый перевод.")
        expected_tokens = _PROTECTED_TOKEN.findall(original)
        received_tokens = _PROTECTED_TOKEN.findall(value)
        if expected_tokens != received_tokens:
            raise AITranslationError(
                f"{marker}: защищённые маркеры изменены.\n"
                f"Ожидалось: {expected_tokens}\nПолучено: {received_tokens}"
            )
        validated[marker] = value
    return validated


def _system_prompt() -> str:
    return """Ты профессиональный локализатор Minecraft-модпаков, специализируешься на FTB Quests и GregTech.
Переводи предоставленные английские игровые строки на естественный русский язык.

Правила:
- Верни только JSON-объект с теми же ключами и строковыми значениями.
- Не добавляй пояснений, Markdown или текста вне JSON.
- Не пропускай, не переименовывай и не объединяй ключи.
- Сохраняй все маркеры вида [[FTB_FMT:...]] и [[FTB_TAG:...]] буквально,
  без изменений и строго в исходном порядке.
- Маркеры — технические плейсхолдеры, их нельзя переводить.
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
    """Translate a marker-to-text JSON file and checkpoint each successful batch."""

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
                        "Сохрани ключи и защищённые маркеры.\n\n"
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
        session_path = output_path.parent / ".sessions" / f"{output_path.stem}.ai.json"
        translated: dict[str, str] = {}

        if resume and session_path.exists():
            try:
                session = json.loads(session_path.read_text(encoding="utf-8"))
                saved = session.get("translations", {})
                if (
                    session.get("source_hash") == source_hash
                    and isinstance(saved, dict)
                    and set(saved) <= set(originals)
                ):
                    translated = _validate_batch(
                        {key: originals[key] for key in saved}, saved
                    ) if saved else {}
            except (OSError, json.JSONDecodeError, AttributeError, AITranslationError):
                translated = {}

        pending = [key for key in originals if key not in translated]
        batches = [
            pending[index:index + batch_size]
            for index in range(0, len(pending), batch_size)
        ]

        for number, keys in enumerate(batches, start=1):
            batch = {key: originals[key] for key in keys}
            result = self._translate_batch(batch)
            translated.update(result)
            checkpoint = {
                "source_file": str(input_path),
                "source_hash": source_hash,
                "model": self.model,
                "translations": translated,
            }
            _atomic_write(
                session_path,
                json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n",
            )
            print(
                f"Пакет {number}/{len(batches)} обработан. "
                f"Переведено: {len(translated)}/{len(originals)}"
            )

        if set(translated) != set(originals):
            raise AITranslationError("Внутренняя ошибка: переведены не все записи.")

        final = _validate_batch(originals, translated)
        _atomic_write(
            output_path,
            json.dumps(final, ensure_ascii=False, indent=2) + "\n",
        )
        if session_path.exists():
            session_path.unlink()
        return output_path
