# Лабораторна робота №5

## Тема: Прикладні бібліотеки Python для аналізу даних та парсингу

**Виконав:** Іванів І. В., група КБ-204
**Варіант 8:** спортивні тренування; одиниця спостереження — тренування.

| Показник | Зміст |
|---|---|
| `x` | тривалість тренування, хв |
| `y` | витрати енергії, ккал |
| Правило відбору | `y >= T`, де `T = 500` ккал |

Номер варіанта береться з `shared/student.py` (`VARIANT_NUMBER = 8`), поріг — з
`labs/lab05/config.py`. Дані синтетичні (архів `lab5_data.zip`, каталог
`variant_08`); поріг — параметр вправи, а не норматив.

## Встановлення

З кореня репозиторію (Python 3.12+):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Структура

```
labs/lab05/
├── main.py           # аргументи, послідовність виконання, запис файлів
├── parsing.py        # parse_page(): HTML → первинні записи (Beautiful Soup)
├── analysis.py       # очищення, групові зведення, NumPy, кореляція (pandas, SciPy)
├── config.py         # налаштування варіанта 8
├── data/variant_08/  # page_1.html, page_2.html
├── results/run_01/   # один комплект вихідних файлів
└── tests/test_pipeline.py
```

## Запуск

```powershell
python -m labs.lab05.main --input-dir labs/lab05/data/variant_08 --output-dir labs/lab05/results/run_02
```

Каталог результатів має бути новим або порожнім: непорожній каталог не
перезаписується. Програма спочатку читає й аналізує всі дані, а файли записує
лише після цього.

## Вихідні файли

- `clean.csv` — чиста таблиця (дати `YYYY-MM-DD`, пропущений `y` — порожня комірка);
- `rejected.csv` — непридатні рядки з первинними полями та колонкою `reason`;
- `group_summary.csv` — `group, rows, known_y, missing_y, mean_y, median_y, above_count`;
- `summary.json` — варіант, поріг, показники якості, результати NumPy і кореляції.

Код завершення `0` — успіх; `1` — відсутній файл чи каталог, неправильний UTF-8,
структура сторінки, непорожній каталог результатів, немає придатних рядків або
помилка запису; `2` — неправильні аргументи.

## Перевірка

```powershell
python -m pytest labs/lab05/tests -q
ruff check labs/lab05
ruff format --check labs/lab05
```
