# Cat Adoption Tracker

Навчальний REST-сервіс притулку для обліку заявок на адопцію котів (курс «Штучний інтелект у
програмній інженерії», ХНУРЕ). Специфікація ЛР1 — у `docs/requirements.md`, `docs/api-contract.md`.

Стек: Python 3.12+ (перевірено на 3.13), FastAPI, Pydantic v2, стандартний `sqlite3`, pytest.

## Відеозахист

- ЛР1: https://youtu.be/W1UUia8m2lo
- ЛР2: https://youtu.be/mVUu1EAx4Sw

## Встановлення

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1   cmd: .venv\Scripts\activate.bat
# Linux/macOS:        source .venv/bin/activate
python -m pip install -r requirements-lock.txt
```

Якщо PowerShell забороняє активацію, викликайте `.venv\Scripts\python.exe -m ...` напряму.

## Запуск

```bash
python -m uvicorn app.main:create_app --factory --host 127.0.0.1
```

Документація API: http://127.0.0.1:8000/docs. Робоча база — `data/app.db` (змінна `CAT_TRACKER_DB`
задає інший шлях). Повторний запуск не дублює довідники й не стирає заявки.

## Тести та лінтер

```bash
python -m pytest -q
python -m ruff check app tests --select E4,E7,E9,F,I
```

Кожен тест працює з окремим файлом SQLite у `tmp_path`; робоча база не використовується.

## Приклад

```bash
curl -X POST http://127.0.0.1:8000/applications -H "Content-Type: application/json" -d "{\"applicant_name\":\"Олена Коваль\",\"applicant_phone\":\"+380501234567\",\"applicant_email\":\"olena@example.com\",\"applicant_address\":\"м. Харків, вул. Сумська, 1\",\"animal_care_experience\":\"CATS\",\"has_other_pets\":false,\"cat_id\":1}"
curl -X POST http://127.0.0.1:8000/applications/1/take -H "Content-Type: application/json" -d "{\"actor_id\":1}"
curl -X PATCH http://127.0.0.1:8000/applications/1/status -H "Content-Type: application/json" -d "{\"status\":\"INTERVIEW\",\"actor_id\":1}"
curl "http://127.0.0.1:8000/applications?group=active&priority=NORMAL"
```

Довідники: волонтери 1 «Volunteer A» і 2 «Volunteer B»; коти CAT-001 «Мурчик», CAT-002 «Луна»
(AVAILABLE), CAT-003 «Сірко», CAT-004 «Плюша» (UNAVAILABLE).

## Навчальні обмеження

- Автентифікації немає: `actor_id` і `author_id` лише декларують, від імені якого волонтера
  виконується дія, і не підтверджують особу (docs/architecture.md, ADR-03).
- Сервіс призначений лише для локального запуску із синтетичними даними.
- Не реалізовано реєстрацію, облікові записи, редагування каталогу котів, пошук за id (requirements §1.2).

## Skill для AI-агентів

Skill `tracker-slice` лежить у `.agents/skills/tracker-slice/` (Codex, Copilot, Cursor, Gemini CLI,
OpenCode). Для Claude Code там само є копія в `.claude/skills/tracker-slice/`; після змін Skill
оновлюйте обидві теки.

## Порада щодо коментаря заявника (ЛР4)

Маршрут `POST /applications/{id}/triage` повертає категорію, пріоритет і короткий підсумок
коментаря заявника. Порада лише показується волонтеру (`needs_review = true`) і нічого не змінює
в заявці. Типово провайдер вимкнено, і порада будується правилами без мережі.

Змінні оточення:

- `CAT_TRACKER_PROVIDER` — `disabled` (типово) або `ollama:<модель>`, наприклад `ollama:qwen3:4b`;
  Ollama має слухати `http://127.0.0.1:11434`.
- `CAT_TRACKER_TRIAGE_MODE` — `basic` (типово: картки обирає сервіс, один виклик) або `agent`
  (модель може один раз попросити картку через `lookup_card`, максимум два виклики).

Офлайн-перевірки (мережа не потрібна):

```bash
python -m pytest tests/test_triage.py -q        # тести R-08 з MockLLM
python scripts/evaluate_triage.py               # метрики правил на TRI-01..TRI-20 -> reports/lr4/
python scripts/lr4_scenarios.py                 # basic vs agent, атаки A1-A4 -> reports/lr4/
```

Набір `data/triage-test.jsonl` синтетичний і зафіксований окремим комітом до написання правил.
