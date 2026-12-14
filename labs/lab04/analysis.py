"""Перевірка відповіді NVD і застосування правила варіанта.

Функції модуля працюють лише з переданими аргументами: не читають файлів,
змінних середовища чи поточного часу, не виконують HTTP-запитів, нічого
не друкують і не змінюють отриманий payload.
"""

import math
from typing import Any

REJECTED_STATUS = "Rejected"


class DataContractError(ValueError):
    """Відповідь NVD порушує очікуваний контракт даних."""


# Допустимі значення полів cvssData (CVSS v3.1)
ALLOWED_VALUES: dict[str, frozenset[str]] = {
    "attackVector": frozenset({"NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"}),
    "attackComplexity": frozenset({"LOW", "HIGH"}),
    "privilegesRequired": frozenset({"NONE", "LOW", "HIGH"}),
    "userInteraction": frozenset({"NONE", "REQUIRED"}),
    "scope": frozenset({"UNCHANGED", "CHANGED"}),
    "confidentialityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "integrityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "availabilityImpact": frozenset({"NONE", "LOW", "HIGH"}),
}

# Правила варіантів: (поріг T, поле cvssData, очікуване значення)
VARIANT_RULES: dict[int, tuple[float, str, str]] = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

_MISSING = object()


def _optional_string(container: dict[str, Any], key: str, where: str) -> str | None:
    """Повернути None для відсутнього поля або непорожній рядок для наявного."""
    value = container.get(key, _MISSING)
    if value is _MISSING:
        return None
    if not isinstance(value, str) or not value.strip():
        raise DataContractError(f"{where}.{key} має бути непорожнім рядком")
    return value


def _select_description(cve: dict[str, Any]) -> str | None:
    """Вибрати перший непорожній англійський опис або None."""
    descriptions = cve.get("descriptions", _MISSING)
    if descriptions is _MISSING:
        return None
    if not isinstance(descriptions, list):
        raise DataContractError("cve.descriptions має бути списком")
    chosen = None
    for item in descriptions:
        if not isinstance(item, dict):
            raise DataContractError("елементи cve.descriptions мають бути об'єктами")
        lang = item.get("lang")
        value = item.get("value")
        if not isinstance(lang, str) or not isinstance(value, str):
            raise DataContractError(
                "lang і value в cve.descriptions мають бути рядками"
            )
        if chosen is None and lang == "en" and value.strip():
            chosen = value
    return chosen


def _is_valid_score(value: Any) -> bool:
    """Перевірити, що оцінка є скінченним числом 0–10, а не bool."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 10


def _select_metric(cve: dict[str, Any]) -> dict[str, Any] | None:
    """Вибрати оцінку CVSS v3.1 і перевірити спільні поля.

    Повертає None, якщо оцінки v3.1 немає. Інакше — словник із ключами
    score, source, version, vector і cvss_data (копія вибраного cvssData).
    """
    metrics = cve.get("metrics", _MISSING)
    if metrics is _MISSING:
        return None
    if not isinstance(metrics, dict):
        raise DataContractError("cve.metrics має бути об'єктом")
    entries = metrics.get("cvssMetricV31", _MISSING)
    if entries is _MISSING:
        return None
    if not isinstance(entries, list):
        raise DataContractError("metrics.cvssMetricV31 має бути списком")
    if not entries:
        return None
    if not all(isinstance(entry, dict) for entry in entries):
        raise DataContractError("елементи cvssMetricV31 мають бути об'єктами")

    selected = next(
        (entry for entry in entries if entry.get("type") == "Primary"), entries[0]
    )

    cvss_data = selected.get("cvssData")
    if not isinstance(cvss_data, dict):
        raise DataContractError("cvssData вибраної оцінки має бути об'єктом")
    score = cvss_data.get("baseScore")
    if not _is_valid_score(score):
        raise DataContractError("baseScore має бути скінченним числом від 0 до 10")

    version = _optional_string(cvss_data, "version", "cvssData")
    if version is not None and version != "3.1":
        raise DataContractError("cvssData.version має дорівнювати '3.1'")

    return {
        "score": score,
        "source": _optional_string(selected, "source", "cvssMetricV31[]"),
        "version": version,
        "vector": _optional_string(cvss_data, "vectorString", "cvssData"),
        "cvss_data": dict(cvss_data),
    }


def extract_record(payload: Any, cve_id: str) -> dict[str, Any] | None:
    """Перевірити відповідь NVD і повернути внутрішній запис або None.

    None означає, що список vulnerabilities порожній (запис не знайдено).

    Формат внутрішнього запису — словник:
        vuln_status: str | None — статус NVD (None, якщо поле відсутнє);
        description: str | None — перший непорожній англійський опис;
        metric: dict | None — вибрана оцінка CVSS v3.1 з ключами
            score, source, version, vector, cvss_data; None для статусу
            Rejected, відсутнього статусу або за відсутності оцінки v3.1.

    Raises:
        ValueError: структура відповіді порушує контракт.
    """
    if not isinstance(payload, dict):
        raise DataContractError("відповідь має бути JSON-об'єктом")
    vulnerabilities = payload.get("vulnerabilities")
    if not isinstance(vulnerabilities, list):
        raise DataContractError("vulnerabilities має бути списком")
    if len(vulnerabilities) > 1:
        raise DataContractError(
            "для точного ідентифікатора очікується не більше 1 запису"
        )
    if not vulnerabilities:
        return None

    item = vulnerabilities[0]
    if not isinstance(item, dict) or not isinstance(item.get("cve"), dict):
        raise DataContractError("елемент vulnerabilities має містити об'єкт cve")
    cve = item["cve"]
    if cve.get("id") != cve_id:
        raise DataContractError("cve.id не збігається із запитаним ідентифікатором")

    status = _optional_string(cve, "vulnStatus", "cve")
    description = _select_description(cve)

    metric = None
    if status is not None and status != REJECTED_STATUS:
        metric = _select_metric(cve)

    return {"vuln_status": status, "description": description, "metric": metric}


def build_report(
    record: dict[str, Any] | None, cve_id: str, variant: int
) -> dict[str, Any]:
    """Застосувати правило варіанта до запису та повернути словник звіту.

    Стани decision перевіряються в порядку: not_found, rejected,
    insufficient_data, review, other.

    Raises:
        ValueError: невідомий варіант або некоректне значення поля варіанта.
    """
    if isinstance(variant, bool) or variant not in VARIANT_RULES:
        raise DataContractError(f"невідомий номер варіанта: {variant!r}")
    threshold, field, expected = VARIANT_RULES[variant]

    report: dict[str, Any] = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    if record is None:
        return report

    report["description"] = record["description"]
    report["vuln_status"] = record["vuln_status"]
    if record["vuln_status"] == REJECTED_STATUS:
        report["decision"] = "rejected"
        return report

    metric = record["metric"]
    if record["vuln_status"] is None or metric is None:
        report["decision"] = "insufficient_data"
        return report

    report["cvss_version"] = metric["version"]
    report["score"] = metric["score"]
    report["score_source"] = metric["source"]
    report["vector"] = metric["vector"]

    cvss_data = metric["cvss_data"]
    if field not in cvss_data:
        report["decision"] = "insufficient_data"
        return report
    observed = cvss_data[field]
    if not isinstance(observed, str) or observed not in ALLOWED_VALUES[field]:
        raise DataContractError(
            f"cvssData.{field} має недопустиме значення: {observed!r}"
        )
    report["observed"] = observed

    if metric["score"] >= threshold and observed == expected:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
