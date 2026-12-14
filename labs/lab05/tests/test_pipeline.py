"""Тести парсингу, очищення, аналізу та запуску ЛР №5."""

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labs.lab05 import analysis, main, parsing

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "variant_08"


def card(record_id="T-001", date="2026-10-19", group="group-1", x="1", y="10"):
    """Створити HTML однієї картки; None пропускає відповідний елемент."""
    parts = [f'<article class="measurement" data-id="{record_id}">']
    parts.append("<h2>Observation <span>1</span></h2>")
    if date is not None:
        parts.append(f'<time datetime="{date}">Date: {date}</time>')
    for name, value in (("group", group), ("x", x), ("y", y)):
        if value is not None:
            parts.append(f'<span class="{name}"> {value} </span>')
    parts.append("</article>")
    return "".join(parts)


def page(*cards, extra=""):
    """Створити сторінку з контейнером main#measurements."""
    return (
        "<html><body><p>Службовий текст 123</p>"
        f'{extra}<main id="measurements">{"".join(cards)}</main></body></html>'
    )


def raw_frame(rows):
    """Скласти первинну таблицю з кортежів (record_id, group, x, y)."""
    records = [
        {
            "source_file": "page_1.html",
            "card_index": i,
            "record_id": rid,
            "observed_at": "2026-10-19",
            "group": group,
            "x": x,
            "y": y,
        }
        for i, (rid, group, x, y) in enumerate(rows, start=1)
    ]
    return pd.DataFrame(records, columns=parsing.RAW_COLUMNS)


# --- Розбір HTML ---


def test_card_inside_container_becomes_record():
    html = page(
        card("A-1", x="12,5", y=" 7 "),
        extra='<aside><span class="y">999999</span></aside>',
    )
    records = parsing.parse_page(html, "page_1.html")
    assert records == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "A-1",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "12,5",
            "y": "7",
        }
    ]


def test_card_outside_container_is_skipped():
    html = (
        f"<html><body>{card('OUT-1')}"
        f'<main id="measurements">{card("IN-1")}</main>'
        f"<footer>{card('OUT-2')}</footer></body></html>"
    )
    records = parsing.parse_page(html, "page_1.html")
    assert [r["record_id"] for r in records] == ["IN-1"]


def test_card_index_counts_from_one():
    html = page(card("A"), card("B"), card("C"))
    assert [r["card_index"] for r in parsing.parse_page(html, "p")] == [1, 2, 3]


def test_missing_elements_become_empty_strings():
    html = page(card("A", date=None, group=None, x=None, y=None))
    record = parsing.parse_page(html, "p")[0]
    assert record["observed_at"] == ""
    assert record["group"] == ""
    assert record["x"] == ""
    assert record["y"] == ""


def test_missing_container_raises():
    with pytest.raises(parsing.PageStructureError):
        parsing.parse_page("<html><body>" + card() + "</body></html>", "p")


def test_container_without_cards_raises():
    with pytest.raises(parsing.PageStructureError):
        parsing.parse_page(page(), "p")


def test_read_pages_real_data():
    raw = parsing.read_pages(DATA_DIR)
    assert len(raw) == 40
    assert (raw["source_file"] == "page_1.html").sum() == 20
    assert "999999" not in set(raw["y"])
    assert raw["x"].map(type).eq(str).all()


# --- Очищення ---


def test_valid_numbers_are_converted():
    result = analysis.clean_data(
        raw_frame([("A", "group-1", "12,5", "0"), ("B", "group-2", "3.5", "1,25")])
    )
    assert result.clean["x"].tolist() == [12.5, 3.5]
    assert result.clean["y"].tolist() == [0.0, 1.25]
    assert result.quality["rejected_count"] == 0


@pytest.mark.parametrize("missing", ["", "—", "   "])
def test_record_with_missing_y_is_kept(missing):
    result = analysis.clean_data(raw_frame([("A", "group-1", "5", missing)]))
    assert result.quality["clean_count"] == 1
    assert result.quality["missing_y_count"] == 1
    assert math.isnan(result.clean.loc[0, "y"])


def test_record_with_bad_y_text_is_rejected():
    result = analysis.clean_data(
        raw_frame([("A", "group-1", "5", "abc"), ("B", "group-1", "5", "1")])
    )
    assert result.quality["rejected_count"] == 1
    assert result.rejected.loc[0, "record_id"] == "A"
    assert result.rejected.loc[0, "y"] == "abc"
    assert "y" in result.rejected.loc[0, "reason"]


@pytest.mark.parametrize(
    "x, y",
    [
        ("-1", "1"),
        ("abc", "1"),
        ("", "1"),
        ("nan", "1"),
        ("inf", "1"),
        ("1", "-0,5"),
        ("1", "inf"),
    ],
)
def test_invalid_numbers_are_rejected(x, y):
    result = analysis.clean_data(raw_frame([("A", "group-1", x, y)]))
    assert result.quality["rejected_count"] == 1
    assert result.quality["clean_count"] == 0


@pytest.mark.parametrize(
    "column, value",
    [
        ("record_id", "  "),
        ("observed_at", "2026-02-30"),
        ("observed_at", "2026-1-5"),
        ("observed_at", "19.10.2026"),
        ("observed_at", ""),
        ("group", "group-5"),
        ("group", ""),
    ],
)
def test_required_fields_are_checked(column, value):
    raw = raw_frame([("A", "group-1", "1", "1")])
    raw.loc[0, column] = value
    result = analysis.clean_data(raw)
    assert result.quality["rejected_count"] == 1
    assert result.rejected.loc[0, "reason"] != ""


def test_duplicate_id_keeps_first_valid_record():
    raw = raw_frame(
        [
            ("A", "group-1", "1", "abc"),  # непридатна перша поява
            ("A", "group-2", "2", "20"),  # перша придатна
            ("B", "group-1", "3", "30"),
            ("A", "group-3", "4", "40"),  # повтор
        ]
    )
    result = analysis.clean_data(raw)
    assert result.quality == {
        "raw_count": 4,
        "rejected_count": 1,
        "duplicate_count": 1,
        "clean_count": 2,
        "missing_y_count": 0,
    }
    first = result.clean[result.clean["record_id"] == "A"].iloc[0]
    assert first["group"] == "group-2"
    assert first["card_index"] == 2


def test_rejected_frame_has_headers_when_empty():
    result = analysis.clean_data(raw_frame([("A", "group-1", "1", "1")]))
    assert list(result.rejected.columns) == [*parsing.RAW_COLUMNS, "reason"]
    assert result.rejected.empty


def test_real_data_quality_counts():
    result = analysis.clean_data(parsing.read_pages(DATA_DIR))
    q = result.quality
    assert q == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert (
        q["raw_count"] == q["rejected_count"] + q["duplicate_count"] + q["clean_count"]
    )
    assert result.clean["group"].value_counts().sort_index().tolist() == [9, 9, 8, 8]
    assert result.clean["x"].dtype == float
    assert result.clean["y"].dtype == float
    assert pd.api.types.is_datetime64_any_dtype(result.clean["observed_at"])


# --- Контрольний приклад розділу 6.2 ---


@pytest.fixture
def control_raw():
    return raw_frame(
        [
            ("C-1", "group-1", "1", "10"),
            ("C-2", "group-1", "2", ""),
            ("C-3", "group-1", "3", "30"),
        ]
    )


def test_control_example_group_summary(control_raw):
    clean = analysis.clean_data(control_raw).clean
    summary = analysis.group_summary(clean, threshold=30)
    assert summary.to_dict("records") == [
        {
            "group": "group-1",
            "rows": 3,
            "known_y": 2,
            "missing_y": 1,
            "mean_y": 20.0,
            "median_y": 20.0,
            "above_count": 1,
        }
    ]


def test_control_example_summary_json(control_raw):
    result = analysis.analyze(control_raw, variant=1, threshold=30)
    assert result.summary == {
        "variant": 1,
        "threshold": 30,
        "quality": {
            "raw_count": 3,
            "rejected_count": 0,
            "duplicate_count": 0,
            "clean_count": 3,
            "missing_y_count": 1,
        },
        "numpy_summary": {"mean_y": 20.0, "std_y": 10.0},
        "correlation": {
            "overall": {"pairs": 2, "r": None, "status": "insufficient_data"},
            "by_group": {
                "group-1": {"pairs": 2, "r": None, "status": "insufficient_data"}
            },
        },
    }


def test_group_without_known_y_has_empty_mean_and_zero_above():
    clean = analysis.clean_data(
        raw_frame([("A", "group-2", "1", ""), ("B", "group-1", "1", "5")])
    ).clean
    summary = analysis.group_summary(clean, threshold=1).set_index("group")
    assert math.isnan(summary.loc["group-2", "mean_y"])
    assert math.isnan(summary.loc["group-2", "median_y"])
    assert summary.loc["group-2", "above_count"] == 0
    assert list(summary.index) == ["group-1", "group-2"]


@pytest.mark.parametrize("threshold, expected", [(499.99, 1), (500, 1), (500.01, 0)])
def test_threshold_boundary_is_inclusive(threshold, expected):
    clean = analysis.clean_data(raw_frame([("A", "group-4", "100", "500")])).clean
    assert analysis.group_summary(clean, threshold)["above_count"].tolist() == [
        expected
    ]


def test_numpy_summary_values():
    clean = pd.DataFrame({"y": [2.0, 4.0, 6.0, 8.0, np.nan]})
    result = analysis.numpy_summary(clean)
    assert result["mean_y"] == pytest.approx(5.0)
    assert result["std_y"] == pytest.approx(2.23606797749979)


def test_numpy_summary_without_known_y():
    assert analysis.numpy_summary(pd.DataFrame({"y": [np.nan, np.nan]})) == {
        "mean_y": None,
        "std_y": None,
    }


def test_numpy_summary_rejects_infinity():
    with pytest.raises(analysis.ComputationError):
        analysis.numpy_summary(pd.DataFrame({"y": [1.0, np.inf]}))


# --- Кореляція ---


def test_pearson_negative_one():
    result = analysis.correlation(
        pd.Series([1.0, 2.0, 3.0]), pd.Series([3.0, 2.0, 1.0])
    )
    assert result["status"] == "ok"
    assert result["pairs"] == 3
    assert result["r"] == pytest.approx(-1.0)


def test_correlation_uses_paired_rows_only():
    x = pd.Series([1.0, 2.0, np.nan, 4.0, 5.0])
    y = pd.Series([2.0, np.nan, 9.0, 8.0, 10.0])
    result = analysis.correlation(x, y)
    assert result["pairs"] == 3
    assert result["r"] == pytest.approx(np.corrcoef([1, 4, 5], [2, 8, 10])[0, 1])


def test_constant_input_status():
    result = analysis.correlation(
        pd.Series([100.0] * 4), pd.Series([1.0, 2.0, 3.0, 4.0])
    )
    assert result == {"pairs": 4, "r": None, "status": "constant_input"}


def test_insufficient_checked_before_constant():
    result = analysis.correlation(pd.Series([1.0, 1.0]), pd.Series([1.0, 1.0]))
    assert result["status"] == "insufficient_data"


def test_real_data_correlation_statuses():
    result = analysis.analyze(parsing.read_pages(DATA_DIR), variant=8, threshold=500)
    corr = result.summary["correlation"]
    assert corr["overall"]["pairs"] == 32
    assert corr["overall"]["status"] == "ok"
    assert corr["by_group"]["group-4"]["status"] == "constant_input"
    assert corr["by_group"]["group-4"]["r"] is None
    assert result.group_summary["known_y"].tolist() == [8, 8, 8, 8]


def test_analyze_without_valid_rows_raises():
    with pytest.raises(analysis.NoValidRowsError):
        analysis.analyze(
            raw_frame([("", "group-1", "1", "1")]), variant=8, threshold=500
        )


def test_all_y_missing_gives_nulls():
    raw = raw_frame(
        [
            ("A", "group-1", "1", ""),
            ("B", "group-1", "2", "—"),
            ("C", "group-2", "3", ""),
        ]
    )
    summary = analysis.analyze(raw, variant=8, threshold=500).summary
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"]["status"] == "insufficient_data"


# --- Запуск програми ---


def run_main(input_dir, output_dir):
    return main.main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])


def test_full_run_creates_four_files(tmp_path, capsys):
    out = tmp_path / "run_01"
    assert run_main(DATA_DIR, out) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(main.OUTPUT_FILES)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 8
    assert summary["threshold"] == 500
    assert summary["quality"]["clean_count"] == 34
    clean_text = (out / "clean.csv").read_text(encoding="utf-8")
    assert "2026-10-19" in clean_text
    assert "V08-033" in clean_text
    assert ",\n" in clean_text.replace("\r\n", "\n")  # пропущений y — порожня комірка
    assert "Unnamed" not in (out / "group_summary.csv").read_text(encoding="utf-8")
    assert "записано" in capsys.readouterr().out


def test_non_empty_output_dir_is_not_overwritten(tmp_path, capsys):
    out = tmp_path / "run"
    out.mkdir()
    (out / "old.txt").write_text("old", encoding="utf-8")
    assert run_main(DATA_DIR, out) == 1
    assert "непорожній" in capsys.readouterr().err
    assert [p.name for p in out.iterdir()] == ["old.txt"]


def test_missing_input_file(tmp_path, capsys):
    (tmp_path / "page_1.html").write_text(page(card()), encoding="utf-8")
    assert run_main(tmp_path, tmp_path / "out") == 1
    err = capsys.readouterr().err
    assert "page_2.html" in err
    assert "Traceback" not in err
    assert not (tmp_path / "out").exists()


def test_missing_input_dir(tmp_path, capsys):
    assert run_main(tmp_path / "nope", tmp_path / "out") == 1
    assert "не знайдено" in capsys.readouterr().err


def test_non_utf8_input(tmp_path, capsys):
    (tmp_path / "page_1.html").write_bytes(page(card(group="група")).encode("cp1251"))
    (tmp_path / "page_2.html").write_text(page(card("B")), encoding="utf-8")
    assert run_main(tmp_path, tmp_path / "out") == 1
    assert "UTF-8" in capsys.readouterr().err


def test_bad_page_structure(tmp_path, capsys):
    (tmp_path / "page_1.html").write_text(
        "<html><body>без контейнера</body></html>", encoding="utf-8"
    )
    (tmp_path / "page_2.html").write_text(page(card("B")), encoding="utf-8")
    assert run_main(tmp_path, tmp_path / "out") == 1
    assert "структура" in capsys.readouterr().err


def test_no_valid_rows_exit_code(tmp_path, capsys):
    for name in parsing.PAGE_FILES:
        (tmp_path / name).write_text(page(card(x="-5")), encoding="utf-8")
    assert run_main(tmp_path, tmp_path / "out") == 1
    assert "придатних" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_all_y_missing_run_writes_nulls(tmp_path):
    for name in parsing.PAGE_FILES:
        (tmp_path / name).write_text(page(card(name, y="—")), encoding="utf-8")
    out = tmp_path / "out"
    assert run_main(tmp_path, out) == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"]["status"] == "insufficient_data"
    rejected = (out / "rejected.csv").read_text(encoding="utf-8").strip()
    assert rejected == "source_file,card_index,record_id,observed_at,group,x,y,reason"


def test_unknown_variant(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(main, "VARIANT_NUMBER", 99)
    assert run_main(DATA_DIR, tmp_path / "out") == 1
    assert "99" in capsys.readouterr().err


def test_arguments_are_required():
    with pytest.raises(SystemExit) as exc_info:
        main.main([])
    assert exc_info.value.code == 2
