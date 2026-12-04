"""Interactive translation manager for FTB Quests files."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
from pathlib import Path
from typing import Callable

from .extractor import extract_text
from .restorer import RestorationError, restore_text

_TOKEN = re.compile(r"\[\[FTB_(?:FMT|TAG):.*?\]\]")


class ManagerError(ValueError):
    """Raised for invalid manager commands or translation data."""


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _validate_translation(marker: str, original: str, translated: str) -> None:
    if not isinstance(translated, str):
        raise ManagerError(f"{marker}: перевод должен быть строкой.")
    expected = _TOKEN.findall(original)
    received = _TOKEN.findall(translated)
    if expected != received:
        raise ManagerError(
            f"{marker}: защищённые маркеры изменены.\n"
            f"Ожидалось: {expected}\nПолучено: {received}"
        )


class TranslationManager:
    """Keeps one translation session in memory and checkpoints every edit."""

    def __init__(self, project_dir=None, input_fn: Callable[[str], str] = input,
                 output_fn: Callable[[str], None] = print) -> None:
        self.project_dir = Path(project_dir or Path.cwd())
        self.input = input_fn
        self.output = output_fn
        self.source_path = None
        self.source_hash = ""
        self.template = ""
        self.originals: dict[str, str] = {}
        self.translations: dict[str, str] = {}
        self.edited: set[str] = set()
        self.current_index = 0
        self.session_path = None

    @property
    def is_open(self) -> bool:
        return self.source_path is not None

    def _require_open(self) -> None:
        if not self.is_open:
            raise ManagerError("Сначала открой файл командой: open имя.snbt")

    def _resolve_source(self, value: str) -> Path:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute() and not candidate.exists():
            in_input = self.project_dir / "input" / candidate
            candidate = in_input if in_input.exists() else self.project_dir / candidate
        if not candidate.is_file():
            raise ManagerError(f"Файл не найден: {candidate}")
        if candidate.suffix.lower() != ".snbt":
            raise ManagerError("Ожидается файл с расширением .snbt")
        return candidate.resolve()

    def open_file(self, value: str) -> None:
        path = self._resolve_source(value)
        source = path.read_text(encoding="utf-8-sig")
        template, originals = extract_text(source)
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()

        self.source_path = path
        self.source_hash = digest
        self.template = template
        self.originals = originals
        self.translations = dict(originals)
        self.edited = set()
        self.current_index = -1
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem)
        self.session_path = (
            self.project_dir / "translations" / ".sessions"
            / f"{safe_stem}-{digest[:12]}.json"
        )

        if self.session_path.exists():
            try:
                saved = json.loads(self.session_path.read_text(encoding="utf-8"))
                values = saved.get("translations", {})
                edited = set(saved.get("edited", []))
                if (saved.get("source_hash") == digest
                        and set(values) == set(originals)
                        and edited <= set(originals)):
                    for marker in originals:
                        _validate_translation(marker, originals[marker], values[marker])
                    self.translations = values
                    self.edited = edited
                    self.output("Найдена предыдущая сессия: изменения восстановлены.")
                else:
                    self.output("Предыдущая сессия не совпадает с исходником; начата новая.")
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                self.output(f"Не удалось загрузить предыдущую сессию: {exc}")

        self._checkpoint()
        self.output(f"Файл открыт: {path.name}")
        self.output(f"Найдено записей: {len(self.originals)}")
        self.output(f"Переведено: {len(self.edited)} / {len(self.originals)}")
        if not self.originals:
            self.output("Переводимых записей не найдено.")

    def _checkpoint(self) -> None:
        if not self.session_path:
            return
        payload = {
            "source_file": str(self.source_path),
            "source_hash": self.source_hash,
            "translations": self.translations,
            "edited": sorted(self.edited, key=lambda key: int(key[1:])),
        }
        _atomic_write(
            self.session_path,
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        )

    def show(self, marker: str | None = None) -> None:
        self._require_open()
        keys = list(self.originals)
        if marker is None:
            if not keys:
                self.output("Записей нет.")
                return
            marker = keys[max(0, min(self.current_index, len(keys) - 1))]
        if marker not in self.originals:
            raise ManagerError(f"Неизвестный маркер: {marker}")
        self.current_index = keys.index(marker)
        status = "переведено" if marker in self.edited else "не переведено"
        self.output(f"\n{marker} [{status}]")
        self.output("ОРИГИНАЛ:")
        self.output(self.originals[marker])
        self.output("ТЕКУЩИЙ ПЕРЕВОД:")
        self.output(self.translations[marker])

    def set_translation(self, marker: str, value: str) -> None:
        self._require_open()
        if marker not in self.originals:
            raise ManagerError(f"Неизвестный маркер: {marker}")
        _validate_translation(marker, self.originals[marker], value)
        self.translations[marker] = value
        self.edited.add(marker)
        self.current_index = list(self.originals).index(marker)
        self._checkpoint()
        self.output(f"{marker} обновлён. Прогресс: {len(self.edited)} / {len(self.originals)}")

    def paste_json(self, raw_json: str) -> None:
        self._require_open()
        try:
            incoming = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ManagerError(f"Некорректный JSON: {exc}") from exc
        if not isinstance(incoming, dict):
            raise ManagerError("Корень JSON должен быть объектом.")
        expected, received = set(self.originals), set(incoming)
        missing = sorted(expected - received, key=lambda key: int(key[1:]))
        extra = sorted(received - expected)
        if missing or extra:
            details = []
            if missing:
                details.append("отсутствуют: " + ", ".join(missing))
            if extra:
                details.append("лишние: " + ", ".join(extra))
            raise ManagerError("Набор ключей не совпадает: " + "; ".join(details))
        for marker, value in incoming.items():
            _validate_translation(marker, self.originals[marker], value)
        self.translations = dict(incoming)
        self.edited = set(incoming)
        self._checkpoint()
        self.output(f"JSON загружен. Переведено: {len(self.edited)} / {len(self.originals)}")

    def next_untranslated(self) -> None:
        self._require_open()
        keys = list(self.originals)
        if not keys:
            self.output("Записей нет.")
            return
        for offset in range(1, len(keys) + 1):
            index = (self.current_index + offset) % len(keys)
            if keys[index] not in self.edited:
                self.current_index = index
                self.show(keys[index])
                return
        self.output("Все записи отмечены как переведённые.")

    def list_entries(self) -> None:
        self._require_open()
        for marker, original in self.originals.items():
            status = "✓" if marker in self.edited else " "
            preview = original.replace("\n", " ")
            if len(preview) > 72:
                preview = preview[:69] + "..."
            self.output(f"[{status}] {marker}: {preview}")

    def status(self) -> None:
        self._require_open()
        total = len(self.originals)
        done = len(self.edited)
        percent = done / total * 100 if total else 100
        self.output(f"Переведено: {done} / {total} ({percent:.1f}%)")
        self.output(f"Осталось: {total - done}")

    def save(self) -> tuple[Path, Path]:
        self._require_open()
        missing = [key for key in self.originals if key not in self.edited]
        if missing:
            preview = ", ".join(missing[:20])
            suffix = "..." if len(missing) > 20 else ""
            raise ManagerError(
                f"Нельзя собрать итоговый файл: не переведено {len(missing)} записей: "
                f"{preview}{suffix}\nИспользуй status, next и set либо paste."
            )

        restored = restore_text(self.template, self.translations)
        stem = self.source_path.stem
        translation_path = self.project_dir / "translations" / f"{stem}.ru.json"
        output_path = self.project_dir / "output" / f"{stem}.ru.snbt"
        translation_json = json.dumps(self.translations, ensure_ascii=False, indent=2) + "\n"

        _atomic_write(translation_path, translation_json)
        _atomic_write(output_path, restored)
        if self.session_path and self.session_path.exists():
            self.session_path.unlink()
        self.output(f"Переводы сохранены: {translation_path}")
        self.output(f"Готовый SNBT: {output_path}")
        return translation_path, output_path

    def help(self) -> None:
        self.output("""
FTB Quest Translator — интерактивный менеджер

ПОСЛЕДОВАТЕЛЬНОСТЬ РАБОТЫ
  1. Запусти менеджер:
       .venv\\Scripts\\python.exe -m ftb_quest_translator.cli manage
  2. Открой исходный файл:
       open ore_generation.snbt
     Если файл лежит в папке input, достаточно его имени.
  3. Просматривай записи:
       show @1
       next
       list
  4. Введи перевод одной записи:
       set @1
     После команды введи текст перевода в следующей строке.
  5. Или вставь весь переведённый JSON:
       paste
     Вставь JSON и заверши ввод точкой на отдельной строке:
       .
  6. Проверь прогресс:
       status
  7. Когда все записи переведены:
       save
     Будут созданы translations/<имя>.ru.json и output/<имя>.ru.snbt.
  8. Заверши работу:
       exit

КОМАНДЫ
  open <файл>       Открыть SNBT и извлечь строки
  show [@N]         Показать оригинал и текущий перевод
  set @N            Ввести или заменить перевод одной записи
  next              Перейти к следующей непереведённой записи
  list              Показать записи и их статус
  status            Показать прогресс
  paste             Вставить полный JSON с переводами (до строки '.')
  save              Проверить и записать JSON и итоговый SNBT
  help              Показать эту справку
  exit              Выйти из менеджера

ВАЖНО
  • Исходный .snbt не изменяется.
  • После set и paste промежуточная сессия сохраняется автоматически.
  • После аварийного закрытия открой тот же неизменённый файл — сессия восстановится.
  • [[FTB_FMT:...]] и [[FTB_TAG:...]] должны сохраниться без изменений и в том же порядке.
  • save не создаёт итоговый файл, пока не переведены все записи.
""")

    def run(self, start_file: str | None = None) -> int:
        self.output("FTB Quest Translator — Translation Manager")
        self.output("Введи help, чтобы увидеть последовательность действий.")
        if start_file:
            try:
                self.open_file(start_file)
            except Exception as exc:
                self.output(f"Ошибка открытия: {exc}")

        while True:
            try:
                raw = self.input("ftbqt> ")
            except (EOFError, KeyboardInterrupt):
                self.output("\nСессия завершена. Изменения сохранены в промежуточной сессии.")
                return 0
            try:
                parts = shlex.split(raw)
                if not parts:
                    continue
                command, *args = parts
                command = command.lower()
                if command in {"exit", "quit"}:
                    self.output("Выход. Незавершённая работа сохранена автоматически.")
                    return 0
                if command in {"help", "?"}:
                    self.help()
                elif command == "open":
                    if len(args) != 1:
                        raise ManagerError("Использование: open <файл.snbt>")
                    self.open_file(args[0])
                elif command == "show":
                    if len(args) > 1:
                        raise ManagerError("Использование: show [@N]")
                    self.show(args[0] if args else None)
                elif command == "set":
                    if len(args) != 1 or args[0] not in self.originals:
                        raise ManagerError("Использование: set @N (маркер должен существовать)")
                    self.set_translation(args[0], self.input("Перевод> "))
                elif command == "next":
                    self.next_untranslated()
                elif command == "list":
                    self.list_entries()
                elif command == "status":
                    self.status()
                elif command == "paste":
                    self._require_open()
                    self.output("Вставь полный JSON. Для завершения введи точку на отдельной строке.")
                    lines = []
                    while True:
                        line = self.input("... ")
                        if line.strip() == ".":
                            break
                        lines.append(line)
                    self.paste_json("\n".join(lines))
                elif command == "save":
                    self.save()
                else:
                    raise ManagerError(f"Неизвестная команда: {command}. Введи help.")
            except (OSError, UnicodeError, ValueError, RestorationError) as exc:
                self.output(f"Ошибка: {exc}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ftb-quest-manager",
        description="Interactive translation manager for FTB Quests SNBT files.",
    )
    parser.add_argument("file", nargs="?", help="Optional SNBT file to open on startup")
    args = parser.parse_args(argv)
    return TranslationManager().run(args.file)


if __name__ == "__main__":
    raise SystemExit(main())
