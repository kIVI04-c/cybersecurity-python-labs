"""Модульні тести перевірки даних і правила варіанта 8."""

import copy
import math

import pytest

from labs.lab04 import analysis
from labs.lab04.tests.factories import CVE_ID, empty_payload, make_metric, make_payload

VARIANT = 8
RULE_8 = {"threshold": 9.0, "field": "scope", "expected": "CHANGED"}


def run(payload, variant=VARIANT):
    """Виконати extract_record і build_report для відповіді."""
    record = analysis.extract_record(payload, CVE_ID)
    return analysis.build_report(record, CVE_ID, variant)


# --- Поріг і ознака варіанта 8: score >= 9.0 і scope == CHANGED ---


@pytest.mark.parametrize(
    "score, scope, expected",
    [
        pytest.param(8.9, "CHANGED", "other", id="below-threshold"),
        pytest.param(9.0, "CHANGED", "review", id="at-threshold"),
        pytest.param(9.1, "CHANGED", "review", id="above-threshold"),
        pytest.param(10.0, "CHANGED", "review", id="max-score"),
        pytest.param(10.0, "UNCHANGED", "other", id="high-score-unchanged"),
        pytest.param(0, "CHANGED", "other", id="zero-score"),
    ],
)
def test_threshold_and_field(score, scope, expected):
    payload = make_payload([make_metric(baseScore=score, scope=scope)])
    report = run(payload)
    assert report["decision"] == expected
    assert report["observed"] == scope
    assert report["score"] == score


def test_sample_gives_other_for_variant_8(sample_payload):
    report = run(sample_payload)
    assert report == {
        "cve_id": CVE_ID,
        "variant": 8,
        "description": "Synthetic vulnerability for offline API testing.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": RULE_8,
        "observed": "UNCHANGED",
        "decision": "other",
    }


def test_sample_gives_review_for_variant_1(sample_payload):
    assert run(sample_payload, variant=1)["decision"] == "review"


@pytest.mark.parametrize(
    "score, expected", [(8.9, "other"), (9.0, "review"), (9.1, "review")]
)
def test_sample_copy_boundary(sample_payload, score, expected):
    # У копії синтетичної відповіді ставимо ознаку варіанта і змінюємо лише оцінку.
    cve = sample_payload["vulnerabilities"][0]["cve"]
    cvss_data = cve["metrics"]["cvssMetricV31"][0]["cvssData"]
    cvss_data["scope"] = "CHANGED"
    cvss_data["baseScore"] = score
    assert run(sample_payload)["decision"] == expected


# --- Стани not_found, rejected, insufficient_data ---


def test_not_found_report():
    report = run(empty_payload())
    assert report == {
        "cve_id": CVE_ID,
        "variant": 8,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": RULE_8,
        "observed": None,
        "decision": "not_found",
    }


def test_extract_record_returns_none_for_empty_list():
    assert analysis.extract_record(empty_payload(), CVE_ID) is None


def test_rejected_ignores_high_score():
    payload = make_payload(
        [make_metric(baseScore=10.0, scope="CHANGED")],
        status="Rejected",
        description="** REJECT ** Duplicate.",
    )
    report = run(payload)
    assert report["decision"] == "rejected"
    assert report["vuln_status"] == "Rejected"
    assert report["description"] == "** REJECT ** Duplicate."
    assert report["score"] is None
    assert report["observed"] is None


def test_rejected_does_not_validate_broken_metrics():
    payload = make_payload(status="Rejected")
    payload["vulnerabilities"][0]["cve"]["metrics"] = None
    assert run(payload)["decision"] == "rejected"


def test_missing_status_gives_insufficient_data():
    payload = make_payload([make_metric(baseScore=10.0)], status=None)
    report = run(payload)
    assert report["decision"] == "insufficient_data"
    assert report["vuln_status"] is None
    assert report["description"] == "Synthetic test record."
    assert report["score"] is None
    assert report["observed"] is None


@pytest.mark.parametrize(
    "metrics_value",
    [
        pytest.param("absent-metrics", id="no-metrics"),
        pytest.param({}, id="no-cvssMetricV31"),
        pytest.param({"cvssMetricV31": []}, id="empty-list"),
        pytest.param({"cvssMetricV30": [{"cvssData": {}}]}, id="only-v30"),
    ],
)
def test_missing_score_gives_insufficient_data(metrics_value):
    payload = make_payload()
    if metrics_value != "absent-metrics":
        payload["vulnerabilities"][0]["cve"]["metrics"] = metrics_value
    report = run(payload)
    assert report["decision"] == "insufficient_data"
    assert report["vuln_status"] == "Analyzed"
    assert report["score"] is None


def test_missing_variant_field_gives_insufficient_data():
    metric = make_metric(baseScore=9.5)
    del metric["cvssData"]["scope"]
    report = run(make_payload([metric]))
    assert report["decision"] == "insufficient_data"
    assert report["score"] == 9.5
    assert report["observed"] is None


# --- Помилкові дані ---


@pytest.mark.parametrize(
    "value",
    [None, "changed", "PARTIAL", 1, True],
    ids=["null", "lowercase", "unknown", "number", "bool"],
)
def test_invalid_variant_field_raises(value):
    payload = make_payload([make_metric(scope=value)])
    with pytest.raises(ValueError):
        run(payload)


@pytest.mark.parametrize(
    "score",
    ["9.8", True, False, None, -0.1, 10.1, math.inf, math.nan],
    ids=["string", "true", "false", "null", "negative", "above-10", "inf", "nan"],
)
def test_invalid_base_score_raises(score):
    payload = make_payload([make_metric(baseScore=score)])
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


def test_missing_base_score_raises():
    metric = make_metric()
    del metric["cvssData"]["baseScore"]
    with pytest.raises(ValueError):
        analysis.extract_record(make_payload([metric]), CVE_ID)


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param([], id="not-dict"),
        pytest.param({}, id="no-vulnerabilities"),
        pytest.param({"vulnerabilities": {}}, id="vulnerabilities-not-list"),
        pytest.param({"vulnerabilities": [{}]}, id="no-cve"),
        pytest.param({"vulnerabilities": [{"cve": []}]}, id="cve-not-dict"),
        pytest.param({"vulnerabilities": ["x"]}, id="item-not-dict"),
    ],
)
def test_invalid_structure_raises(payload):
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


def test_two_records_raise():
    payload = make_payload()
    payload["vulnerabilities"].append(copy.deepcopy(payload["vulnerabilities"][0]))
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


def test_mismatched_id_raises():
    payload = make_payload(cve_id="CVE-2099-99999")
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


@pytest.mark.parametrize("status", ["", "   ", 5, None])
def test_invalid_present_status_raises(status):
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["vulnStatus"] = status
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


@pytest.mark.parametrize(
    "metrics, cvss_list",
    [
        pytest.param(None, None, id="metrics-null"),
        pytest.param([], None, id="metrics-list"),
        pytest.param({}, None, id="cvssMetricV31-null"),
        pytest.param({}, {}, id="cvssMetricV31-dict"),
        pytest.param({}, ["x"], id="element-not-dict"),
    ],
)
def test_invalid_metrics_types_raise(metrics, cvss_list):
    payload = make_payload()
    cve = payload["vulnerabilities"][0]["cve"]
    if isinstance(metrics, dict):
        metrics = {"cvssMetricV31": cvss_list}
    cve["metrics"] = metrics
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


def test_cvss_data_not_dict_raises():
    metric = make_metric()
    metric["cvssData"] = "CVSS:3.1/AV:N"
    with pytest.raises(ValueError):
        analysis.extract_record(make_payload([metric]), CVE_ID)


@pytest.mark.parametrize(
    "key, value",
    [
        ("version", "3.0"),
        ("version", ""),
        ("version", None),
        ("vectorString", ""),
        ("vectorString", 7),
    ],
)
def test_invalid_optional_cvss_fields_raise(key, value):
    payload = make_payload([make_metric(**{key: value})])
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


def test_invalid_source_raises():
    metric = make_metric()
    metric["source"] = ""
    with pytest.raises(ValueError):
        analysis.extract_record(make_payload([metric]), CVE_ID)


def test_absent_optional_fields_become_none():
    metric = make_metric(baseScore=9.5)
    del metric["source"]
    del metric["cvssData"]["version"]
    del metric["cvssData"]["vectorString"]
    report = run(make_payload([metric]))
    assert report["score_source"] is None
    assert report["cvss_version"] is None
    assert report["vector"] is None
    assert report["decision"] == "review"


# --- Вибір оцінки ---


def test_primary_has_priority_over_earlier_secondary():
    payload = make_payload(
        [
            make_metric("cna@example.org", "Secondary", baseScore=9.9, scope="CHANGED"),
            make_metric("nvd@nist.gov", "Primary", baseScore=7.5, scope="UNCHANGED"),
        ]
    )
    report = run(payload)
    assert report["score"] == 7.5
    assert report["score_source"] == "nvd@nist.gov"
    assert report["observed"] == "UNCHANGED"
    assert report["decision"] == "other"


def test_first_primary_is_chosen_among_several():
    payload = make_payload(
        [
            make_metric("a@example.org", "Primary", baseScore=9.3, scope="CHANGED"),
            make_metric("b@example.org", "Primary", baseScore=5.0, scope="UNCHANGED"),
        ]
    )
    report = run(payload)
    assert report["score_source"] == "a@example.org"
    assert report["decision"] == "review"


def test_first_metric_chosen_without_primary():
    payload = make_payload(
        [
            make_metric("first@example.org", "Secondary", baseScore=9.6),
            make_metric("second@example.org", "Secondary", baseScore=4.0),
        ]
    )
    report = run(payload)
    assert report["score"] == 9.6
    assert report["score_source"] == "first@example.org"
    assert report["decision"] == "review"


def test_score_and_field_come_from_same_metric():
    # Висока оцінка Primary без ознаки та ознака в Secondary не поєднуються.
    payload = make_payload(
        [
            make_metric("nvd@nist.gov", "Primary", baseScore=9.8, scope="UNCHANGED"),
            make_metric("cna@example.org", "Secondary", baseScore=6.0, scope="CHANGED"),
        ]
    )
    assert run(payload)["decision"] == "other"


def test_invalid_other_metric_is_not_analysed():
    payload = make_payload(
        [
            make_metric(baseScore=9.2),
            {"source": "x", "type": "Secondary", "cvssData": "broken"},
        ]
    )
    assert run(payload)["decision"] == "review"


# --- Опис ---


def test_first_non_empty_english_description():
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["descriptions"] = [
        {"lang": "es", "value": "Descripción"},
        {"lang": "en", "value": "   "},
        {"lang": "en", "value": "English text"},
        {"lang": "en", "value": "Second"},
    ]
    record = analysis.extract_record(payload, CVE_ID)
    assert record["description"] == "English text"


def test_description_absent_or_no_english():
    payload = make_payload()
    cve = payload["vulnerabilities"][0]["cve"]
    cve["descriptions"] = [{"lang": "uk", "value": "Опис"}]
    assert analysis.extract_record(payload, CVE_ID)["description"] is None
    del cve["descriptions"]
    assert analysis.extract_record(payload, CVE_ID)["description"] is None


@pytest.mark.parametrize(
    "descriptions",
    [None, "text", [None], [{"lang": "en"}], [{"lang": 1, "value": "x"}]],
)
def test_invalid_descriptions_raise(descriptions):
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["descriptions"] = descriptions
    with pytest.raises(ValueError):
        analysis.extract_record(payload, CVE_ID)


# --- Чистота функцій ---


def test_payload_is_not_modified(sample_payload):
    before = copy.deepcopy(sample_payload)
    run(sample_payload)
    assert sample_payload == before


@pytest.mark.parametrize("variant", [0, 16, True, "8"])
def test_build_report_rejects_unknown_variant(variant):
    with pytest.raises(ValueError):
        analysis.build_report(None, CVE_ID, variant)
