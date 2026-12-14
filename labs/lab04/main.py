"""Консольна утиліта ЛР №4: перегляд запису CVE з NVD і правило варіанта."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import requests

from labs.lab04 import analysis, api_client
from shared.student import VARIANT_NUMBER

CVE_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")
MIN_VARIANT = 1
MAX_VARIANT = 15

EXIT_OK = 0
EXIT_DATA_ERROR = 1
EXIT_USAGE_ERROR = 2


def _cve_id(value: str) -> str:
    """Перевірити повний збіг ідентифікатора із шаблоном CVE (з регістром)."""
    if CVE_PATTERN.fullmatch(value) is None:
        raise argparse.ArgumentTypeError(
            f"некоректний ідентифікатор CVE: {value!r} (очікується CVE-РРРР-NNNN)"
        )
    return value


def build_parser() -> argparse.ArgumentParser:
    """Створити розбирач аргументів командного рядка."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab04.main",
        description="Перегляд запису CVE з NVD та застосування правила варіанта.",
    )
    parser.add_argument(
        "--cve", required=True, type=_cve_id, help="ідентифікатор, напр. CVE-2021-44228"
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="шлях до локальної відповіді NVD (JSON); мережеві запити не виконуються",
    )
    return parser


def load_response(path: Path) -> Any:
    """Прочитати локальну відповідь NVD з UTF-8 JSON-файла.

    Raises:
        OSError: файл неможливо прочитати.
        UnicodeDecodeError: файл не в кодуванні UTF-8.
        json.JSONDecodeError: вміст не є коректним JSON.
    """
    with Path(path).open(encoding="utf-8") as file:
        return json.load(file)


def _error(message: str) -> int:
    """Вивести повідомлення про помилку у stderr і повернути код 1."""
    print(f"Помилка: {message}", file=sys.stderr)
    return EXIT_DATA_ERROR


def _valid_variant(value: Any) -> bool:
    """Перевірити, що номер варіанта — ціле число 1–15, не bool."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_VARIANT <= value <= MAX_VARIANT
    )


class FetchError(Exception):
    """Помилка отримання чи читання даних із зрозумілим повідомленням."""


def _read_local(path: Path) -> Any:
    """Прочитати локальну відповідь, перетворивши помилки на FetchError."""
    try:
        return load_response(path)
    except FileNotFoundError:
        raise FetchError(f"файл не знайдено: {path}") from None
    except UnicodeDecodeError:
        raise FetchError(f"файл не є текстом у кодуванні UTF-8: {path}") from None
    except json.JSONDecodeError:
        raise FetchError(f"файл містить некоректний JSON: {path}") from None
    except OSError:
        raise FetchError(f"не вдалося прочитати файл: {path}") from None


def _fetch_remote(cve_id: str) -> Any:
    """Отримати відповідь NVD API, перетворивши помилки на FetchError.

    Повний текст мережевого винятку й тіло відповіді не виводяться.
    """
    try:
        return api_client.fetch_response(cve_id)
    except requests.exceptions.Timeout:
        raise FetchError("NVD API не відповів у межах таймауту") from None
    except requests.exceptions.ConnectionError:
        raise FetchError("не вдалося з'єднатися з NVD API") from None
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "невідомо"
        raise FetchError(
            f"NVD API повернув HTTP-помилку зі статусом {status}"
        ) from None
    except api_client.UnexpectedStatusError as exc:
        raise FetchError(
            f"NVD API повернув неочікуваний статус {exc.status_code}"
        ) from None
    except requests.exceptions.JSONDecodeError:
        raise FetchError("відповідь NVD API не є коректним JSON") from None
    except requests.exceptions.RequestException:
        raise FetchError("запит до NVD API завершився помилкою") from None


def main(argv: list[str] | None = None) -> int:
    """Запустити утиліту та повернути код завершення (0, 1 або 2)."""
    if not _valid_variant(VARIANT_NUMBER):
        print(
            f"Помилка: VARIANT_NUMBER має бути цілим числом від 1 до 15, "
            f"отримано {VARIANT_NUMBER!r}",
            file=sys.stderr,
        )
        return EXIT_USAGE_ERROR

    args = build_parser().parse_args(argv)

    try:
        if args.input is not None:
            payload = _read_local(args.input)
        else:
            payload = _fetch_remote(args.cve)
    except FetchError as exc:
        return _error(str(exc))

    try:
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    except ValueError as exc:
        return _error(f"некоректна структура даних NVD: {exc}")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
