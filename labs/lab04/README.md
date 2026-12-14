# Лабораторна робота №4

## Тема: Інтеграція із зовнішніми Web API та автоматизоване тестування Python-коду

**Виконав:** Іванів І. В., група КБ-204
**Варіант 8:** «Зміна меж впливу» — `score >= 9.0` і `cvssData.scope == "CHANGED"`
у тій самій вибраній оцінці CVSS v3.1. Номер варіанта береться з
`shared/student.py` (`VARIANT_NUMBER = 8`).

Утиліта шукає запис CVE у National Vulnerability Database (NVD CVE API 2.0)
або в локальному JSON-файлі, перевіряє структуру відповіді, вибирає оцінку
CVSS v3.1 і формує JSON-звіт за правилом варіанта.

## Встановлення

Усі команди виконуються з кореня репозиторію (Python 3.12+):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Структура

```
labs/lab04/
├── main.py            # аргументи CLI, виклик функцій, повідомлення
├── api_client.py      # build_headers() і fetch_response() — один GET-запит
├── analysis.py        # extract_record() і build_report() — перевірка та правило
├── data/nvd_sample.json  # синтетична відповідь CVE-2099-10001
└── tests/             # conftest, factories, тести аналізу, клієнта та CLI
```

## Запуск

Локальний режим (без мережі):

```powershell
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
```

Мережевий режим (один ручний запит до NVD):

```powershell
python -m labs.lab04.main --cve CVE-2021-44228
```

Необов'язковий ключ API передається лише через змінну середовища
`NVD_API_KEY` (у заголовку `apiKey`, не в URL). Не зберігайте ключ у файлах.

## Формат звіту

`cve_id`, `variant`, `description`, `vuln_status`, `cvss_version`, `score`,
`score_source`, `vector`, `rule` (`threshold`, `field`, `expected`),
`observed`, `decision`. Значення `decision` у порядку перевірки:
`not_found` → `rejected` → `insufficient_data` → `review` → `other`.

Коди завершення: `0` — звіт сформовано; `1` — помилка отримання, читання
чи перевірки даних; `2` — неправильні аргументи або номер варіанта.

## Перевірка

```powershell
python -m pytest labs/lab04/tests -q
ruff check labs/lab04
ruff format --check labs/lab04
```

Тести не звертаються до мережі: `tests/conftest.py` видаляє `NVD_API_KEY` і
забороняє `requests.sessions.Session.request` перед кожним тестом.
