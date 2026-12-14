"""Очищення первинної таблиці, групові зведення та обчислення."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

VALID_GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y_MARKS = frozenset({"", "—", "–"})
DATE_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
MIN_PAIRS = 3
CLEAN_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]


class NoValidRowsError(ValueError):
    """Після очищення не залишилося придатних рядків."""


class ComputationError(ArithmeticError):
    """Обчислення дало NaN або нескінченність."""


@dataclass
class CleanResult:
    """Результат очищення: чиста таблиця, відхилення та показники якості."""

    clean: pd.DataFrame
    rejected: pd.DataFrame
    quality: dict[str, int]


@dataclass
class AnalysisResult:
    """Повний результат аналізу, готовий до запису у файли."""

    clean: pd.DataFrame
    rejected: pd.DataFrame
    group_summary: pd.DataFrame
    summary: dict[str, Any]


def to_number(text: pd.Series) -> pd.Series:
    """Перетворити текст на числа: прибрати пробіли, кому замінити крапкою.

    Текст, який не є числом, стає NaN (errors="coerce").
    """
    prepared = text.fillna("").astype(str).str.strip().str.replace(",", ".")
    return pd.to_numeric(prepared, errors="coerce")


def _valid_dates(text: pd.Series) -> pd.Series:
    """Перевірити, що дата — реальна календарна дата точно у форматі YYYY-MM-DD."""
    text = text.fillna("").astype(str)
    matches = text.str.fullmatch(DATE_PATTERN)
    parsed = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    return matches & parsed.notna()


def _non_negative_finite(values: pd.Series) -> pd.Series:
    """Маска скінченних невід'ємних чисел."""
    as_float = values.astype(float)
    return pd.Series(np.isfinite(as_float), index=values.index) & (as_float >= 0)


def clean_data(raw: pd.DataFrame) -> CleanResult:
    """Застосувати правила очищення розділу 3.3 у визначеному порядку.

    1) обов'язкові поля record_id, observed_at, group; 2) x і відомий y —
    скінченні невід'ємні числа, y може бути пропущений ("", "—");
    3) непридатні рядки — до rejected з причиною; 4) дублікати record_id
    серед придатних рядків — залишається перша поява.
    """
    raw = raw.reset_index(drop=True)
    record_id = raw["record_id"].fillna("").astype(str).str.strip()
    group = raw["group"].fillna("").astype(str).str.strip()
    x_text = raw["x"].fillna("").astype(str).str.strip()
    y_text = raw["y"].fillna("").astype(str).str.strip()

    x_value = to_number(x_text)
    y_missing = y_text.isin(MISSING_Y_MARKS)
    y_value = to_number(y_text).where(~y_missing)

    checks = [
        (record_id == "", "порожній record_id"),
        (
            ~_valid_dates(raw["observed_at"]),
            "observed_at не є реальною датою YYYY-MM-DD",
        ),
        (~group.isin(VALID_GROUPS), "group не є одним із group-1 – group-4"),
        (x_text == "", "x відсутній"),
        (~_non_negative_finite(x_value), "x не є скінченним невід'ємним числом"),
        (
            ~y_missing & ~_non_negative_finite(y_value),
            "y не є скінченним невід'ємним числом",
        ),
    ]
    reason = pd.Series("", index=raw.index, dtype=object)
    for mask, message in checks:
        reason = reason.mask(mask & (reason == ""), message)

    # Для причин із числами додаємо первинне значення, щоб пояснення було конкретним.
    x_bad = reason == "x не є скінченним невід'ємним числом"
    reason[x_bad] = reason[x_bad] + ": " + x_text[x_bad]
    y_bad = reason == "y не є скінченним невід'ємним числом"
    reason[y_bad] = reason[y_bad] + ": " + y_text[y_bad]

    invalid = reason != ""
    rejected = raw[invalid].copy()
    rejected["reason"] = reason[invalid]

    valid = pd.DataFrame(
        {
            "source_file": raw["source_file"],
            "card_index": raw["card_index"],
            "record_id": record_id,
            "observed_at": pd.to_datetime(
                raw["observed_at"].where(~invalid), format="%Y-%m-%d", errors="coerce"
            ),
            "group": group,
            "x": x_value.astype(float),
            "y": y_value.astype(float),
        }
    )[~invalid]
    clean = valid.drop_duplicates(subset="record_id", keep="first")
    clean = clean.reset_index(drop=True)[CLEAN_COLUMNS]

    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": len(valid) - len(clean),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    balance = (
        quality["rejected_count"] + quality["duplicate_count"] + quality["clean_count"]
    )
    if quality["raw_count"] != balance:
        raise ComputationError("порушено рівність raw = rejected + duplicate + clean")
    return CleanResult(
        clean=clean, rejected=rejected.reset_index(drop=True), quality=quality
    )


def group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Побудувати зведення за групами; above_count рахує лише відомі y >= T."""
    grouped = clean.assign(above=clean["y"] >= threshold).groupby("group", sort=True)
    summary = grouped.agg(
        rows=("y", "size"),
        known_y=("y", "count"),
        mean_y=("y", "mean"),
        median_y=("y", "median"),
        above_count=("above", "sum"),
    ).reset_index()
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    summary["above_count"] = summary["above_count"].astype(int)
    columns = [
        "group",
        "rows",
        "known_y",
        "missing_y",
        "mean_y",
        "median_y",
        "above_count",
    ]
    return summary[columns].sort_values("group").reset_index(drop=True)


def numpy_summary(clean: pd.DataFrame) -> dict[str, float | None]:
    """Обчислити середнє та стандартне відхилення (ddof=0) усіх відомих y.

    Якщо відомих y немає, обидва значення None.

    Raises:
        ComputationError: масив містить нескінченні значення або результат не скінченний.
    """
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.all(np.isfinite(values)):
        raise ComputationError("масив y містить нескінченні значення")
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=0))
    if not (np.isfinite(mean) and np.isfinite(std)):
        raise ComputationError("середнє або стандартне відхилення не є скінченним")
    return {"mean_y": mean, "std_y": std}


def correlation(x: pd.Series, y: pd.Series) -> dict[str, Any]:
    """Обчислити коефіцієнт Пірсона для повних пар (x, y) з тих самих рядків.

    Статус: insufficient_data (< 3 пар), constant_input (сталий стовпець) або ok.

    Raises:
        ComputationError: бібліотека повернула нескінченне чи невизначене значення.
    """
    mask = x.notna() & y.notna()
    x_pairs = x[mask].to_numpy(dtype=float)
    y_pairs = y[mask].to_numpy(dtype=float)
    pairs = int(mask.sum())
    if pairs < MIN_PAIRS:
        return {"pairs": pairs, "r": None, "status": "insufficient_data"}
    if np.ptp(x_pairs) == 0 or np.ptp(y_pairs) == 0:
        return {"pairs": pairs, "r": None, "status": "constant_input"}
    r = float(stats.pearsonr(x_pairs, y_pairs).statistic)
    if not np.isfinite(r):
        raise ComputationError("коефіцієнт Пірсона не є скінченним")
    return {"pairs": pairs, "r": r, "status": "ok"}


def correlations(clean: pd.DataFrame) -> dict[str, Any]:
    """Кореляція для всього чистого набору та окремо для кожної групи."""
    by_group = {
        name: correlation(part["x"], part["y"])
        for name, part in clean.groupby("group", sort=True)
    }
    return {"overall": correlation(clean["x"], clean["y"]), "by_group": by_group}


def analyze(raw: pd.DataFrame, variant: int, threshold: float) -> AnalysisResult:
    """Очистити дані й виконати весь аналіз без запису файлів.

    Raises:
        NoValidRowsError: після очищення немає придатних рядків.
        ComputationError: невизначений результат обчислень.
    """
    cleaned = clean_data(raw)
    if cleaned.clean.empty:
        raise NoValidRowsError("після очищення не залишилося придатних рядків")
    summary = {
        "variant": variant,
        "threshold": threshold,
        "quality": cleaned.quality,
        "numpy_summary": numpy_summary(cleaned.clean),
        "correlation": correlations(cleaned.clean),
    }
    return AnalysisResult(
        clean=cleaned.clean,
        rejected=cleaned.rejected,
        group_summary=group_summary(cleaned.clean, threshold),
        summary=summary,
    )
