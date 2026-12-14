"""Розбір HTML-сторінок: HTML → первинні записи."""

from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup, Tag

PAGE_FILES = ("page_1.html", "page_2.html")
CONTAINER_SELECTOR = "main#measurements"
CARD_SELECTOR = "article.measurement"
RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]


class PageStructureError(ValueError):
    """Сторінка не містить очікуваного контейнера або карток."""


def _field_text(card: Tag, selector: str) -> str:
    """Повернути текст поля картки без крайніх пробілів або порожній рядок."""
    element = card.select_one(selector)
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


def parse_page(html: str, source_file: str) -> list[dict[str, object]]:
    """Розібрати текст HTML і повернути первинні записи карток.

    Картки шукаються лише всередині контейнера main#measurements, а всі поля
    збираються в межах однієї картки. x і y залишаються рядками; відсутнє
    поле зберігається як порожній рядок. Функція не читає файлів і не
    перетворює чисел.

    Raises:
        PageStructureError: немає контейнера або карток у ньому.
    """
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one(CONTAINER_SELECTOR)
    if container is None:
        raise PageStructureError(
            f"{source_file}: не знайдено контейнер {CONTAINER_SELECTOR}"
        )
    cards = container.select(CARD_SELECTOR)
    if not cards:
        raise PageStructureError(
            f"{source_file}: у контейнері немає карток {CARD_SELECTOR}"
        )

    records = []
    for index, card in enumerate(cards, start=1):
        time_element = card.select_one("time")
        observed_at = ""
        if time_element is not None:
            observed_at = str(time_element.get("datetime", "")).strip()
        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": str(card.get("data-id", "")).strip(),
                "observed_at": observed_at,
                "group": _field_text(card, ".group"),
                "x": _field_text(card, ".x"),
                "y": _field_text(card, ".y"),
            }
        )
    return records


def read_pages(input_dir: Path) -> pd.DataFrame:
    """Прочитати page_1.html і page_2.html (UTF-8) та скласти первинну таблицю.

    Raises:
        FileNotFoundError: файл сторінки відсутній.
        UnicodeDecodeError: файл не в кодуванні UTF-8.
        PageStructureError: неправильна структура сторінки.
    """
    records: list[dict[str, object]] = []
    for name in PAGE_FILES:
        html = (Path(input_dir) / name).read_text(encoding="utf-8")
        records.extend(parse_page(html, name))
    return pd.DataFrame(records, columns=RAW_COLUMNS)
