# Зрізи Cat Adoption Tracker

Зрізи взято з колонки slice у docs/traceability.csv. Маршрути розміщено в app/main.py.

## A. Створення й читання
- Код (app/): schemas.py, services.py, main.py, database.py
- Тести (tests/): conftest.py, test_applications.py
- Читати: docs/requirements.md §3.1, §3.4, §6; docs/api-contract.md §2.1–2.4, §2.6
- Критерії: US-01 (AC-01-01…AC-01-07), US-02 (AC-02-05)
- Сценарії: T01, T02, T03, T16

## B. Зміни й стани
- Код (app/): schemas.py, services.py, main.py
- Тести (tests/): test_status.py, test_changes.py
- Читати: docs/requirements.md §3.3 (історія), §4 (матриця, права, каскад, завершені),
  §5 (PATCH), §6.2; docs/api-contract.md §2.7–2.10, §2.13
- Маршрут GET /applications/{id}/history належить цьому зрізу: події пишуть операції B,
  і критерії AC-04-01, AC-06-01, AC-06-04 без нього не перевірити (зміна v1).
- Критерії: US-03, US-04, US-05, US-06
- Сценарії: T06, T07, T08, T09, T10, T11, T12, T13

## C. Коментарі
- Код (app/): schemas.py, services.py, main.py
- Тести (tests/): test_comments.py
- Читати: docs/requirements.md §3.2, §4.4; docs/api-contract.md §2.11–2.12
- Критерії: US-07 (AC-07-01…AC-07-05)
- Сценарії: T14, T15

## D. Фільтри
- Код (app/): schemas.py, services.py, main.py
- Тести (tests/): test_filters.py
- Читати: docs/requirements.md §3.1 (переліки), §7 (порядок); docs/api-contract.md §2.5
- Критерії: US-02 (AC-02-01…AC-02-04)
- Сценарії: T04, T05

## E. Рекомендація R-08 (ЛР4)
- Код (app/): triage.py, main.py (лише маршрут /triage)
- Дані: data/category_cards.json (не змінювати ідентифікатори карток); data/triage-*.jsonl не змінювати
- Тести (tests/): test_triage.py
- Читати: docs/requirements.md §8 US-08 (AC-08-01…AC-08-06); docs/api-contract.md §2.14;
  docs/architecture.md ADR-02
- Заборони зрізу: провайдер не читає файлів і не змінює заявку; еталонні мітки не передаються
  класифікатору; не додавати повторних запитів для виправлення JSON
- Сценарії: T17, T18
