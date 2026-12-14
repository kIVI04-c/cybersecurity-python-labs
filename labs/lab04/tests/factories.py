"""Побудова синтетичних відповідей NVD для тестів."""

from typing import Any

CVE_ID = "CVE-2099-10001"


def make_cvss_data(**overrides: Any) -> dict[str, Any]:
    """Створити новий словник cvssData, замінивши поля з overrides."""
    data: dict[str, Any] = {
        "version": "3.1",
        "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
        "baseScore": 10.0,
        "attackVector": "NETWORK",
        "attackComplexity": "LOW",
        "privilegesRequired": "NONE",
        "userInteraction": "NONE",
        "scope": "CHANGED",
        "confidentialityImpact": "HIGH",
        "integrityImpact": "HIGH",
        "availabilityImpact": "HIGH",
    }
    data.update(overrides)
    return data


def make_metric(
    source: str = "nvd@nist.gov", metric_type: str = "Primary", **cvss: Any
) -> dict[str, Any]:
    """Створити один елемент cvssMetricV31."""
    return {"source": source, "type": metric_type, "cvssData": make_cvss_data(**cvss)}


def make_payload(
    metrics: list[dict[str, Any]] | None = None,
    status: str | None = "Analyzed",
    cve_id: str = CVE_ID,
    description: str = "Synthetic test record.",
) -> dict[str, Any]:
    """Створити відповідь NVD з одним записом.

    metrics=None означає відсутність поля metrics; status=None — відсутність
    vulnStatus.
    """
    cve: dict[str, Any] = {
        "id": cve_id,
        "descriptions": [{"lang": "en", "value": description}],
    }
    if status is not None:
        cve["vulnStatus"] = status
    if metrics is not None:
        cve["metrics"] = {"cvssMetricV31": metrics}
    return {
        "startIndex": 0,
        "totalResults": 1,
        "vulnerabilities": [{"cve": cve}],
    }


def empty_payload() -> dict[str, Any]:
    """Створити відповідь без знайдених записів."""
    return {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}
