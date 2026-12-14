"""Клієнт NVD CVE API 2.0: формування заголовків і один GET-запит."""

import os
from typing import Any

import requests

NVD_API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
API_KEY_ENV = "NVD_API_KEY"
# (час встановлення з'єднання, час очікування між отриманням даних), секунди
REQUEST_TIMEOUT = (3.05, 10)
EXPECTED_STATUS = 200


class UnexpectedStatusError(Exception):
    """Сервер повернув статус, відмінний від 200, який не є HTTP-помилкою.

    Наприклад, 204 або перенаправлення 3xx, яке клієнт не виконує.
    """

    def __init__(self, status_code: int) -> None:
        super().__init__(f"неочікуваний HTTP-статус {status_code}")
        self.status_code = status_code


def build_headers() -> dict[str, str]:
    """Повернути заголовки запиту до NVD API.

    Ключ читається зі змінної середовища NVD_API_KEY під час виклику.
    Відсутнє, порожнє або пробільне значення означає запуск без ключа.
    """
    headers = {"Accept": "application/json"}
    api_key = (os.getenv(API_KEY_ENV) or "").strip()
    if api_key:
        headers["apiKey"] = api_key
    return headers


def fetch_response(cve_id: str) -> Any:
    """Виконати один GET-запит до NVD за ідентифікатором CVE.

    Повертає декодоване JSON-тіло відповіді без семантичної перевірки.

    Raises:
        requests.exceptions.Timeout: перевищено таймаут з'єднання або читання.
        requests.exceptions.ConnectionError: не вдалося з'єднатися із сервісом.
        requests.exceptions.HTTPError: сервер повернув статус 4xx або 5xx.
        UnexpectedStatusError: статус не 200, але й не HTTP-помилка.
        requests.exceptions.JSONDecodeError: тіло не є коректним JSON.
    """
    response = requests.get(
        NVD_API_URL,
        params={"cveId": cve_id},
        headers=build_headers(),
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
    )
    response.raise_for_status()
    if response.status_code != EXPECTED_STATUS:
        raise UnexpectedStatusError(response.status_code)
    return response.json()
