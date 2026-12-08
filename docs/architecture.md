# Cat Adoption Tracker — архітектура (ЛР1)

Бізнес-правила, поля й коди помилок визначено в `requirements.md`; тут — лише розподіл відповідальності та рішення. Стек: Python 3.12, FastAPI, Pydantic v2, стандартний `sqlite3`, pytest + TestClient.

## 1. Схема компонентів (3 компоненти)

```mermaid
flowchart LR
    C[Клієнт: Swagger UI /docs, pytest TestClient] -->|HTTP JSON| API

    subgraph APP[Cat Adoption Tracker, 127.0.0.1]
      API["1. API-шар<br/>routes.py + schemas.py<br/>• форма входу (Pydantic, extra=forbid)<br/>• HTTP-коди й тіла помилок"]
      SVC["2. Сервіс<br/>services.py<br/>• матриця переходів, контексти V-U/V-A/V-O<br/>• каскад ADOPTED, take, пріоритет<br/>• фільтри AND, PATCH контактів<br/>• події історії в тій самій транзакції"]
      DB["3. Доступ до даних<br/>database.py<br/>• схема, сид довідників<br/>• параметризовані запити, транзакції<br/>• BEGIN IMMEDIATE / умовні UPDATE"]
      API --> SVC --> DB
      SVC -.->|ЛР4, опційно| REC["Порт Recommender<br/>(R-08, без виклику LLM у ЛР1–3)"]
    end
    DB --> F[(SQLite file<br/>data/app.db або tmp_path у тестах)]
```

| Компонент | Відповідає за | Не робить |
|---|---|---|
| API-шар (`routes.py`, `schemas.py`, `main.py`) | Розбір і валідацію форми тіла/запиту (requirements §3, крок 1 у §6.2); перетворення результатів і доменних помилок сервісу на HTTP-коди з `api-contract.md`; `create_app(db_path)`. | Не перевіряє стани, права й унікальність. |
| Сервіс (`services.py`) | Кроки 2–6 порядку перевірок §6.2: існування, контекст актора (§4.2), «=» (RD-05), матриця §4.1, каскад §4.3, правила PATCH §5, запис історії. Кидає доменні винятки з `code` (§6.1). | Не знає про HTTP і SQL-синтаксис. |
| Доступ до даних (`database.py`) | Схема таблиць, FK, ідемпотентний сид волонтерів і котів, з'єднання, транзакції, лише параметризовані запити (NFR-L06). | Не містить бізнес-правил. |

Точка розширення ЛР4: інтерфейс `Recommender.suggest(application) -> {suggested_priority, summary}` викликається лише окремим маршрутом рекомендації; сервіс не викликає його в операціях R-01…R-07 і ніколи не записує результат у заявку (ADR-02).

## 2. Модель сутностей (5 сутностей)

```mermaid
erDiagram
    VOLUNTEER ||--o{ APPLICATION : "assigned_volunteer_id (0..1)"
    CAT ||--o{ APPLICATION : "cat_id (0..1)"
    APPLICATION ||--o{ APPLICATION_COMMENT : "application_id"
    VOLUNTEER ||--o{ APPLICATION_COMMENT : "author_id"
    APPLICATION ||--o{ APPLICATION_HISTORY : "application_id"

    VOLUNTEER { int id PK
      text name }
    CAT { int id PK
      text code UK
      text name
      text availability }
    APPLICATION { int id PK
      text applicant_name
      text applicant_phone
      text applicant_email
      text applicant_address
      text animal_care_experience
      text animal_care_experience_details
      int has_other_pets
      text other_pets_details
      text applicant_comment
      int cat_id FK
      text status
      text priority
      int assigned_volunteer_id FK
      text rejection_reason
      text cancellation_reason
      text created_at
      text updated_at }
    APPLICATION_COMMENT { int id PK
      int application_id FK
      int author_id FK
      text text
      text created_at }
    APPLICATION_HISTORY { int id PK
      int application_id FK
      text event_type
      text source
      int actor_id
      text old_value
      text new_value
      text details
      text created_at }
```

`code` заявки (`APP-001`) не зберігається, а обчислюється з `id` (RD-10). Обмеження `CHECK` на переліки статусу, пріоритету, доступності й типів подій дублюють валідацію як запобіжник, а не як джерело правил.

## 3. Потік типової операції: APPROVED → ADOPTED

1. API: тіло `{"status": "ADOPTED", "actor_id": 1}` проходить схему (крок 1).
2. Сервіс у транзакції `BEGIN IMMEDIATE`: читає заявку (404) → контекст актора (403) → «=» → матриця + `cat_id ≠ null` (409) → оновлює заявку, пише подію → кіт UNAVAILABLE → для інших активних заявок того самого кота: REJECTED + подія SYSTEM.
3. `COMMIT`; будь-який виняток → `ROLLBACK`, жодних часткових змін (NFR-L04).
4. API повертає 200 з актуальною заявкою.

## 4. Architecture Decision Records

### ADR-01. SQLite і локальний запуск

- **Контекст.** Навчальний сервіс для ЛР2–ЛР4; один притулок (SRS §2.3), синтетичні дані, демонстрація через `/docs`, потрібні атомарні каскади (FR-108) і захист від гонок (FR-45, FR-74).
- **Варіанти.** (а) SQLite-файл + `sqlite3`; (б) PostgreSQL у Docker; (в) зберігання в пам'яті/JSON-файлі.
- **Рішення.** (а) SQLite з `PRAGMA foreign_keys=ON`, транзакціями `BEGIN IMMEDIATE` і умовними `UPDATE`; шлях до БД передається в `create_app(db_path)`.
- **Причина.** Нуль інфраструктури, транзакції ACID достатні для каскаду й гонок, тести отримують окремий файл у `tmp_path`. (б) додає Docker, який поза обсягом; (в) не дає транзакцій і не переживає перезапуск.
- **Наслідки / обмеження.** Один процес-писач; блокування на рівні всієї БД — прийнятно для локального використання. Перехід на іншу СУБД потребуватиме заміни лише `database.py`. Сервіс не призначений для публічного розміщення.

### ADR-02. AI-рекомендація відокремлена і не змінює заявку

- **Контекст.** R-08 (ЛР4) — підказка пріоритету й підсумок. SRS забороняє автоматичну зміну пріоритету (FR-81) і автоматичні рішення за відповідями заявника (FR-42); поза межами — «автоматизоване оцінювання заявників» (SRS §1.3).
- **Варіанти.** (а) окремий порт `Recommender` і окремий маршрут, результат лише повертається; (б) виклик LLM під час створення заявки з автозаповненням `priority`; (в) фонове перекласифікування заявок.
- **Рішення.** (а). Результат показується волонтеру; змінити пріоритет він може лише звичайною операцією пріоритету з власним `actor_id`.
- **Причина.** (б) і (в) порушують FR-81/FR-42 і роблять основний процес залежним від доступності LLM (NFR-L08).
- **Наслідки / обмеження.** Основні операції працюють без мережі; рекомендацію можна вимкнути конфігурацією; у тестах ЛР2–ЛР3 використовується заглушка або порт не підключений.

### ADR-03. Декларативний `actor_id` замість автентифікації (додатковий)

- **Контекст.** SRS ґрунтується на ролях (FR-67–FR-85), макети ПЗ — на контекстах V-U/V-A/V-O, а методичка виключає автентифікацію й рольову авторизацію.
- **Варіанти.** (а) `actor_id` у тілі запиту; (б) заголовок `X-Volunteer-Id`; (в) не моделювати права.
- **Рішення.** (а) — поле у тілі операцій волонтера (статус, take, пріоритет, коментар).
- **Причина.** Зберігає правила SRS і узгодженість з макетами без підсистеми входу; (в) втратило б половину бізнес-правил. Тіло, на відміну від заголовка, валідується тією ж схемою й видно у Swagger.
- **Наслідки / обмеження.** Сервер не підтверджує особу (requirements §1.3); 403 означає порушення бізнес-правила для заявленого актора, а не захист від зловмисника. При додаванні автентифікації `actor_id` буде замінено ідентифікатором із сесії без зміни сервісу.


## 5. Порада щодо коментаря (ЛР4)

```
волонтер ── POST /applications/{id}/triage ──► main.triage_application
                                                 │ 1. get_application (404 до будь-якого виклику)
                                                 ▼
                                           triage.Triage.run(applicant_comment)
             basic:  сервіс обирає ≤2 картки ──► провайдер (1 виклик) ──► Suggestion (strict)
             agent:  провайдер обирає дію ──► lookup_card: картку читає СЕРВІС і додає в prompt
                                           └─► finish ──► Suggestion (strict)      (≤2 виклики)
                                                 │ помилка / тайм-аут / >4096 Б / зайве поле
                                                 ▼
                                           RuleBasedClassifier (fallback, error_code)
                                                 ▼
                              відповідь 200, needs_review = true; БД не змінюється
```

Модель не має доступу до БД, файлів і маршрутів зміни. Єдина дія, яку вона може обрати, — попросити одну картку з фіксованого списку C-HEALTH, C-HOUSING, C-VISIT, C-OTHER; читає картку сервіс. Текст коментаря передається як дані в окремому блоці, інструкції в ньому не виконуються.
