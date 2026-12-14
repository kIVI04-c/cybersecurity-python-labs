"""Тести HTTP-клієнта з підміною requests.get."""

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CVE_ID = "CVE-2099-10001"


def make_response(status_code=200, payload=None):
    """Створити двійник успішної відповіді Requests."""
    response = Mock(spec=requests.Response)
    response.status_code = status_code
    response.headers = {"Content-Type": "application/json; charset=utf-8"}
    response.json.return_value = payload
    return response


def test_build_headers_without_key():
    assert api_client.build_headers() == {"Accept": "application/json"}


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_build_headers_with_blank_key(monkeypatch, value):
    monkeypatch.setenv("NVD_API_KEY", value)
    assert api_client.build_headers() == {"Accept": "application/json"}


def test_build_headers_with_fake_key(monkeypatch):
    monkeypatch.setenv("NVD_API_KEY", "  fake-test-key-123  ")
    assert api_client.build_headers() == {
        "Accept": "application/json",
        "apiKey": "fake-test-key-123",
    }


def test_key_is_read_at_call_time(monkeypatch):
    assert "apiKey" not in api_client.build_headers()
    monkeypatch.setenv("NVD_API_KEY", "later-key")
    assert api_client.build_headers()["apiKey"] == "later-key"


def test_fetch_uses_expected_request(monkeypatch):
    payload = {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}
    response = make_response(payload=payload)
    fake_get = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    assert api_client.fetch_response(CVE_ID) == payload
    fake_get.assert_called_once_with(
        URL,
        params={"cveId": CVE_ID},
        headers={"Accept": "application/json"},
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()


def test_fetch_sends_key_in_header_not_url(monkeypatch):
    monkeypatch.setenv("NVD_API_KEY", "fake-key")
    fake_get = Mock(return_value=make_response(payload={"vulnerabilities": []}))
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    api_client.fetch_response(CVE_ID)
    args, kwargs = fake_get.call_args
    assert args == (URL,)
    assert kwargs["headers"] == {"Accept": "application/json", "apiKey": "fake-key"}
    assert kwargs["params"] == {"cveId": CVE_ID}


@pytest.mark.parametrize(
    "error",
    [
        requests.exceptions.ConnectTimeout("connect"),
        requests.exceptions.ReadTimeout("read"),
        requests.exceptions.ConnectionError("refused"),
    ],
    ids=["connect-timeout", "read-timeout", "connection-error"],
)
def test_fetch_propagates_network_errors(monkeypatch, error):
    monkeypatch.setattr(api_client.requests, "get", Mock(side_effect=error))
    with pytest.raises(type(error)):
        api_client.fetch_response(CVE_ID)


@pytest.mark.parametrize("status", [403, 404, 500, 503])
def test_fetch_http_error(monkeypatch, status):
    response = make_response(status_code=status)
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"{status} error", response=response
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.exceptions.HTTPError) as exc_info:
        api_client.fetch_response(CVE_ID)
    assert exc_info.value.response.status_code == status
    response.json.assert_not_called()


@pytest.mark.parametrize("status", [204, 301, 302])
def test_fetch_unexpected_status(monkeypatch, status):
    response = make_response(status_code=status)
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(api_client.UnexpectedStatusError) as exc_info:
        api_client.fetch_response(CVE_ID)
    assert exc_info.value.status_code == status
    response.json.assert_not_called()


def test_fetch_invalid_json(monkeypatch):
    response = make_response()
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.exceptions.JSONDecodeError):
        api_client.fetch_response(CVE_ID)


def test_real_network_is_blocked():
    with pytest.raises(AttributeError):
        requests.get(URL, timeout=1)
