"""ЛР №5: дві HTML-сторінки → відтворюваний аналітичний звіт."""

import argparse
import json
import sys
from pathlib import Path

from labs.lab05 import analysis, parsing
from labs.lab05.config import VARIANTS
from shared.student import VARIANT_NUMBER

OUTPUT_FILES = ("clean.csv", "rejected.csv", "group_summary.csv", "summary.json")
EXIT_OK = 0
EXIT_ERROR = 1


class RunError(Exception):
    """Помилка запуску з повідомленням для користувача."""


def build_parser() -> argparse.ArgumentParser:
    """Створити розбирач аргументів командного рядка."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab05.main",
        description="Парсинг HTML-сторінок варіанта та аналіз даних.",
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="каталог з page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="новий або порожній каталог результатів",
    )
    return parser


def _load_raw(input_dir: Path):
    """Прочитати й розібрати сторінки, перетворивши помилки на RunError."""
    if not input_dir.is_dir():
        raise RunError(f"каталог вхідних даних не знайдено: {input_dir}")
    try:
        return parsing.read_pages(input_dir)
    except FileNotFoundError as exc:
        raise RunError(f"файл не знайдено: {exc.filename}") from None
    except UnicodeDecodeError:
        raise RunError(
            f"файл у каталозі {input_dir} не є текстом у кодуванні UTF-8"
        ) from None
    except parsing.PageStructureError as exc:
        raise RunError(f"неправильна структура сторінки: {exc}") from None
    except OSError as exc:
        raise RunError(f"не вдалося прочитати файл: {exc.filename}") from None


def _check_output_dir(output_dir: Path) -> None:
    """Дозволити лише новий або порожній каталог результатів."""
    if output_dir.exists():
        if not output_dir.is_dir():
            raise RunError(f"шлях результатів не є каталогом: {output_dir}")
        if any(output_dir.iterdir()):
            raise RunError(
                f"каталог результатів непорожній: {output_dir}; "
                "виберіть новий або порожній каталог (файли не перезаписано)"
            )


def _csv_frame(frame):
    """Підготувати таблицю до CSV: дати у форматі YYYY-MM-DD."""
    frame = frame.copy()
    if "observed_at" in frame and hasattr(frame["observed_at"], "dt"):
        frame["observed_at"] = frame["observed_at"].dt.strftime("%Y-%m-%d")
    return frame


def write_outputs(result: analysis.AnalysisResult, output_dir: Path) -> None:
    """Записати чотири вихідні файли в UTF-8 (CSV без індексу)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    _csv_frame(result.clean).to_csv(
        output_dir / "clean.csv", index=False, encoding="utf-8"
    )
    result.rejected.to_csv(output_dir / "rejected.csv", index=False, encoding="utf-8")
    result.group_summary.to_csv(
        output_dir / "group_summary.csv", index=False, encoding="utf-8"
    )
    text = json.dumps(result.summary, ensure_ascii=False, indent=2, allow_nan=False)
    (output_dir / "summary.json").write_text(text + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Запустити обробку та повернути код завершення."""
    args = build_parser().parse_args(argv)
    try:
        settings = VARIANTS.get(VARIANT_NUMBER)
        if settings is None:
            raise RunError(f"налаштування для варіанта {VARIANT_NUMBER!r} відсутні")
        _check_output_dir(args.output_dir)
        raw = _load_raw(args.input_dir)
        try:
            result = analysis.analyze(raw, VARIANT_NUMBER, settings.threshold)
        except analysis.NoValidRowsError as exc:
            raise RunError(str(exc)) from None
        except analysis.ComputationError as exc:
            raise RunError(f"помилка обчислення: {exc}") from None
    except RunError as exc:
        print(f"Помилка: {exc}", file=sys.stderr)
        return EXIT_ERROR

    try:
        write_outputs(result, args.output_dir)
    except OSError as exc:
        print(
            f"Помилка: не вдалося записати результати в {args.output_dir} "
            f"({exc.strerror}); результат неповний",
            file=sys.stderr,
        )
        return EXIT_ERROR

    quality = result.summary["quality"]
    print(
        f"Варіант {VARIANT_NUMBER}: {settings.domain}, поріг T = {settings.threshold}\n"
        f"Карток: {quality['raw_count']}, відхилено: {quality['rejected_count']}, "
        f"повторів: {quality['duplicate_count']}, чистих: {quality['clean_count']}, "
        f"пропусків y: {quality['missing_y_count']}\n"
        f"Результати записано в {args.output_dir}: {', '.join(OUTPUT_FILES)}"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
