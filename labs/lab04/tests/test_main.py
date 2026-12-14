"""Інтеграційні тести командного інтерфейсу."""

import json
from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client, main
from labs.lab04.tests.conftest import SAMPLE_PATH
from labs.lab04.tests.factories import CVE_ID, empty_payload, make_metric, make_payload


def write_json(path, data):
    """Записати дані у тимчасовий JSON-файл і повернути шлях рядком."""
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


@pytest.fixture
def forbid_fetch(monkeypatch):
    """Підмінити fetch_response двійником, який не повинен викликатися."""
    fake = Mock(side_effect=AssertionError("мережевий запит не очікувався"))
    monkeypatch.setattr(main.api_client, "fetch_response", fake)
    return fake


def test_local_run_with_sample(capsys, forbid_fetch):
    code = main.main(["--cve", CVE_ID, "--input", str(SAMPLE_PATH)])
    out, err = capsys.readouterr()

    assert code == 0
    assert err == ""
    report = json.loads(out)
    assert report["variant"] == 8
    assert report["score"] == 9.8
    assert report["rule"] == {"threshold": 9.0, "field": "scope", "expected": "CHANGED"}
    assert report["observed"] == "UNCHANGED"
    assert report["decision"] == "other"
    forbid_fetch.assert_not_called()


def test_local_run_review(tmp_path, capsys, forbid_fetch):
    path = write_json(
        tmp_path / "r.json", make_payload([make_metric(baseScore=9.0, scope="CHANGED")])
    )
    assert main.main(["--cve", CVE_ID, "--input", path]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


def test_local_run_not_found(tmp_path, capsys, forbid_fetch):
    path = write_json(tmp_path / "empty.json", empty_payload())
    assert main.main(["--cve", CVE_ID, "--input", path]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["decision"] == "not_found"
    assert report["score"] is None


def test_output_keeps_non_ascii(tmp_path, capsys, forbid_fetch):
    path = write_json(tmp_path / "u.json", make_payload(description="Тест — ü"))
    main.main(["--cve", CVE_ID, "--input", path])
    assert "Тест — ü" in capsys.readouterr().out


def test_missing_file(tmp_path, capsys, forbid_fetch):
    code = main.main(["--cve", CVE_ID, "--input", str(tmp_path / "missing.json")])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert "файл не знайдено" in err
    assert "Traceback" not in err


def test_invalid_json_file(tmp_path, capsys, forbid_fetch):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    code = main.main(["--cve", CVE_ID, "--input", str(path)])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert "некоректний JSON" in err


def test_non_utf8_file(tmp_path, capsys, forbid_fetch):
    path = tmp_path / "cp1251.json"
    path.write_bytes('{"опис": 1}'.encode("cp1251"))
    assert main.main(["--cve", CVE_ID, "--input", str(path)]) == 1
    assert "UTF-8" in capsys.readouterr().err


def test_input_is_directory(tmp_path, capsys, forbid_fetch):
    assert main.main(["--cve", CVE_ID, "--input", str(tmp_path)]) == 1
    assert "файл" in capsys.readouterr().err


def test_invalid_structure_exit_code(tmp_path, capsys, forbid_fetch):
    path = write_json(tmp_path / "s.json", {"vulnerabilities": "nope"})
    code = main.main(["--cve", CVE_ID, "--input", path])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert "некоректна структура" in err


def test_invalid_variant_field_exit_code(tmp_path, capsys, forbid_fetch):
    path = write_json(tmp_path / "f.json", make_payload([make_metric(scope=None)]))
    assert main.main(["--cve", CVE_ID, "--input", path]) == 1
    assert "scope" in capsys.readouterr().err


def test_mismatched_cve_in_file(capsys, forbid_fetch):
    code = main.main(["--cve", "CVE-2099-10002", "--input", str(SAMPLE_PATH)])
    assert code == 1
    assert "не збігається" in capsys.readouterr().err


@pytest.mark.parametrize(
    "cve",
    [
        "cve-2021-44228",
        "CVE-21-44228",
        "CVE-2021-442",
        "CVE-2021-44228x",
        " CVE-2021-1",
    ],
)
def test_invalid_cve_argument(capsys, cve):
    with pytest.raises(SystemExit) as exc_info:
        main.main(["--cve", cve])
    assert exc_info.value.code == 2
    assert "CVE" in capsys.readouterr().err


def test_cve_argument_is_required(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main.main([])
    assert exc_info.value.code == 2


@pytest.mark.parametrize("variant", [0, 16, True, "8", 8.0, None])
def test_invalid_variant_number(monkeypatch, capsys, variant):
    monkeypatch.setattr(main, "VARIANT_NUMBER", variant)
    code = main.main(["--cve", CVE_ID, "--input", str(SAMPLE_PATH)])
    out, err = capsys.readouterr()
    assert code == 2
    assert out == ""
    assert "VARIANT_NUMBER" in err


def test_other_variant_via_monkeypatch(monkeypatch, capsys):
    monkeypatch.setattr(main, "VARIANT_NUMBER", 1)
    assert main.main(["--cve", CVE_ID, "--input", str(SAMPLE_PATH)]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


# --- Мережевий режим із підміною fetch_response або requests.get ---


def test_network_mode_calls_fetch(monkeypatch, capsys):
    fake = Mock(return_value=make_payload([make_metric(baseScore=9.9)]))
    monkeypatch.setattr(main.api_client, "fetch_response", fake)
    assert main.main(["--cve", CVE_ID]) == 0
    fake.assert_called_once_with(CVE_ID)
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


@pytest.mark.parametrize(
    "error, message",
    [
        (requests.exceptions.ConnectTimeout(), "таймаут"),
        (requests.exceptions.ReadTimeout(), "таймаут"),
        (requests.exceptions.ConnectionError(), "з'єднатися"),
        (requests.exceptions.TooManyRedirects(), "помилкою"),
    ],
)
def test_network_errors_exit_1(monkeypatch, capsys, error, message):
    monkeypatch.setattr(api_client.requests, "get", Mock(side_effect=error))
    code = main.main(["--cve", CVE_ID])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert message in err
    assert "Traceback" not in err


def test_http_error_exit_1_without_body(monkeypatch, capsys):
    monkeypatch.setenv("NVD_API_KEY", "secret-fake-key")
    response = Mock(spec=requests.Response)
    response.status_code = 404
    response.text = "<html>secret body</html>"
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "404 Client Error for url with secret-fake-key", response=response
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    code = main.main(["--cve", CVE_ID])
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert "404" in err
    assert "secret" not in err
    assert "not_found" not in err


def test_unexpected_status_exit_1(monkeypatch, capsys):
    response = Mock(spec=requests.Response)
    response.status_code = 301
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    assert main.main(["--cve", CVE_ID]) == 1
    assert "301" in capsys.readouterr().err


def test_invalid_json_response_exit_1(monkeypatch, capsys):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.json.side_effect = requests.exceptions.JSONDecodeError("bad", "{", 1)
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    assert main.main(["--cve", CVE_ID]) == 1
    assert "відповідь NVD API не є коректним JSON" in capsys.readouterr().err
