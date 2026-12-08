# Cat Adoption Tracker — API-контракт (ЛР1)

Базова адреса: `http://127.0.0.1:8000`. Формат: JSON, UTF-8. Інтерактивна документація: `/docs`.
Поля, типи, межі, матриця переходів, права актора, правила PATCH і порядок перевірок **не дублюються** тут, а беруться з `requirements.md`:
поля — §3, переходи — §4.1, права — §4.2, каскад ADOPTED — §4.3, завершені заявки — §4.4, PATCH — §5, коди помилок і порядок перевірок — §6.

## 1. Відображення результатів на HTTP

| Результат (requirements §6.1) | HTTP | Тіло |
|---|---|---|
| Створено | 201 | ресурс |
| Прочитано / змінено / «=» без змін | 200 | ресурс або список |
| Порожній результат фільтра | 200 | `[]` |
| Валідація | 422 | `{"detail": [{"loc": ["body", "<поле>"], "msg": "...", "type": "..."}]}` — стандартна форма FastAPI; для довідникових id (`cat_id`, `actor_id`, `author_id`) — та сама форма |
| Не знайдено | 404 | `{"detail": {"code": "APPLICATION_NOT_FOUND", "message": "..."}}` |
| Заборонено актору | 403 | `{"detail": {"code": "ACTOR_NOT_ALLOWED", "message": "..."}}` |
| Конфлікт стану | 409 | `{"detail": {"code": "<INVALID_TRANSITION / CAT_REQUIRED / CAT_UNAVAILABLE / ACTIVE_APPLICATION_EXISTS / ALREADY_ASSIGNED / APPLICATION_FINISHED / CONTACTS_LOCKED>", "message": "..."}}` |

Кожна ситуація має рівно один HTTP-код. Нечислове `{id}` у шляху → 422. Порядок: 422 → 404 → 403 → «=» (200) → 409 → успіх.

Ресурс **Application** у відповідях містить усі поля requirements §3.1 (зокрема `code`). Ресурс **HistoryEvent** — поля §3.3 без `actor_id`.

## 2. Маршрути

### 2.1 `GET /health`
Технічна перевірка. **200** `{"status": "ok"}`.

### 2.2 `GET /volunteers`
Довідник волонтерів (§3.4). **200** `[{"id": 1, "name": "Volunteer A"}, {"id": 2, "name": "Volunteer B"}]`.

### 2.3 `GET /cats`
Довідник котів (§3.4), за зростанням `id`. **200** `[{"id": 1, "code": "CAT-001", "name": "Мурчик", "availability": "AVAILABLE"}, …]`.

### 2.4 `POST /applications` — R-01
- **Body:** `applicant_name`, `applicant_phone`, `applicant_email`, `applicant_address`, `animal_care_experience`, `has_other_pets` (обов'язкові); `animal_care_experience_details`, `other_pets_details`, `applicant_comment`, `cat_id` (необов'язкові). Інші поля → 422.
- **201** — Application (`status` SUBMITTED, `priority` NORMAL, `assigned_volunteer_id` null) + подія історії `null → SUBMITTED`.
- **422** — форма/межі; `cat_id` неіснуючого кота; `other_pets_details` при `has_other_pets=false`.
- **409** `CAT_UNAVAILABLE` — кіт UNAVAILABLE. **409** `ACTIVE_APPLICATION_EXISTS` — є активна заявка з тим самим нормалізованим email. (Спершу перевіряється кіт, потім email.)

### 2.5 `GET /applications` — R-02
- **Query (усі необов'язкові):** `status` (перелік статусів), `priority` (`NORMAL`/`HIGH`), `group` (`active`/`finished`). Комбінуються через AND.
- **200** — масив Application за зростанням `id`; `[]`, якщо збігів немає (зокрема `group=active&status=ADOPTED`).
- **422** — невідоме значення будь-якого параметра.

### 2.6 `GET /applications/{id}` — R-02
**200** Application. **404** `APPLICATION_NOT_FOUND`.

### 2.7 `PATCH /applications/{id}` — R-03 (контакти заявника)
- **Body:** непорожня підмножина `applicant_name`, `applicant_phone`, `applicant_email`, `applicant_address`. Правила — requirements §5.
- **200** — оновлена Application (або незмінна, якщо значення ті самі).
- **422** — `{}`, `null`, невідоме/нередаговане поле, межі. **404**. **409** `CONTACTS_LOCKED` — статус не SUBMITTED/INTERVIEW. **409** `ACTIVE_APPLICATION_EXISTS` — email зайнятий іншою активною заявкою.

### 2.8 `PATCH /applications/{id}/status` — R-04
- **Body:** `status` (обов'язкове); `actor_id` (обов'язкове для всіх статусів, крім CANCELLED); `reason` (необов'язкове, ≤ 500, допускається лише для `REJECTED` і `CANCELLED`).
- **200** — Application після переходу; при ADOPTED — уже після каскаду §4.3. «=» → 200 без змін.
- **422** — невідомий статус, бракує `actor_id`, `actor_id ∉ {1,2}`, `reason` для іншого статусу. **404**.
- **403** `ACTOR_NOT_ALLOWED` — V-O; або `actor_id` передано разом із CANCELLED.
- **409** `INVALID_TRANSITION` — перехід поза матрицею §4.1. **409** `CAT_REQUIRED` — ADOPTED без `cat_id`.

### 2.9 `POST /applications/{id}/take` — R-05
- **Body:** `{"actor_id": 1}`.
- **200** — Application з `assigned_volunteer_id = actor_id` + подія ASSIGNED; повторний take тим самим волонтером → 200 без змін.
- **422**. **404**. **409** `ALREADY_ASSIGNED` — призначена іншому (перевіряється першим). **409** `APPLICATION_FINISHED` — заявка завершена.

### 2.10 `PATCH /applications/{id}/priority` — R-05
- **Body:** `{"priority": "HIGH", "actor_id": 1}`, обидва обов'язкові.
- **200** — Application + подія PRIORITY_CHANGED; те саме значення → 200 без змін.
- **422**. **404**. **403** `ACTOR_NOT_ALLOWED` — V-O. **409** `APPLICATION_FINISHED`.

### 2.11 `POST /applications/{id}/comments` — R-06
- **Body:** `{"author_id": 1, "text": "..."}`.
- **201** — `{"id", "application_id", "author_id", "text", "created_at"}`; заявка не змінюється.
- **422** — порожній/пробільний текст, > 2000 символів, `author_id ∉ {1,2}`. **404**. **403** `ACTOR_NOT_ALLOWED` — автор не є призначеним волонтером (у т. ч. заявка неназначена).

### 2.12 `GET /applications/{id}/comments` — R-06
**200** масив коментарів за зростанням `id` (може бути `[]`). **404**.

### 2.13 `GET /applications/{id}/history` — R-07
**200** масив HistoryEvent за зростанням `id`; для щойно створеної заявки — одна подія. **404**.

### 2.14 `POST /applications/{id}/triage` — R-08 (ЛР4)
- **Body:** немає. Режим задають змінні оточення `CAT_TRACKER_PROVIDER` (`disabled` типово або `ollama:<модель>`) і `CAT_TRACKER_TRIAGE_MODE` (`basic` / `agent`).
- **200** — `{"application_id", "suggestion": {"category", "priority", "summary"}, "source": "rule_based|mock|llm", "fallback_used", "error_code": null|"disabled"|"invalid_output"|"timeout"|"unavailable", "needs_review": true, "retrieved_card_ids": [...], "latency_ms"}`. Заявка, коментарі й історія не змінюються.
- **404** `APPLICATION_NOT_FOUND` — до звернення до провайдера. **422** — нечисловий id.

## 3. Приклади

### 3.1 Створення — успіх
```http
POST /applications
{"applicant_name": "  Олена Коваль ", "applicant_phone": "+380501234567",
 "applicant_email": "Olena@Example.com", "applicant_address": "м. Харків, вул. Сумська, 1",
 "animal_care_experience": "CATS", "has_other_pets": false, "cat_id": 1}
```
```http
201 Created
{"id": 1, "code": "APP-001", "applicant_name": "Олена Коваль", "applicant_phone": "+380501234567",
 "applicant_email": "olena@example.com", "applicant_address": "м. Харків, вул. Сумська, 1",
 "animal_care_experience": "CATS", "animal_care_experience_details": "", "has_other_pets": false,
 "other_pets_details": "", "applicant_comment": "", "cat_id": 1, "status": "SUBMITTED",
 "priority": "NORMAL", "assigned_volunteer_id": null, "rejection_reason": null,
 "cancellation_reason": null, "created_at": "2026-12-08T10:00:00Z", "updated_at": "2026-12-08T10:00:00Z"}
```

### 3.2 Створення — помилки
```http
POST /applications   {…, "cat_id": 3}
409 Conflict
{"detail": {"code": "CAT_UNAVAILABLE", "message": "Кіт CAT-003 недоступний для нової заявки"}}
```
```http
POST /applications   {…, "priority": "HIGH"}
422 Unprocessable Entity
{"detail": [{"loc": ["body", "priority"], "msg": "Extra inputs are not permitted", "type": "extra_forbidden"}]}
```

### 3.3 Зміна статусу — успіх і помилки
```http
PATCH /applications/1/status   {"status": "INTERVIEW", "actor_id": 1}
200 OK   {"id": 1, "status": "INTERVIEW", …}
```
```http
PATCH /applications/5/status   {"status": "SUBMITTED", "actor_id": 1}     # заявка 5 у REJECTED
409 Conflict
{"detail": {"code": "INVALID_TRANSITION", "message": "Перехід REJECTED → SUBMITTED не дозволено"}}
```
```http
PATCH /applications/2/status   {"status": "REJECTED", "actor_id": 1}      # заявка призначена волонтеру 2
403 Forbidden
{"detail": {"code": "ACTOR_NOT_ALLOWED", "message": "Заявка призначена іншому волонтеру"}}
```

### 3.4 Коментар — успіх і помилки
```http
POST /applications/1/comments   {"author_id": 1, "text": "Співбесіду призначено на 10.12"}
201 Created
{"id": 1, "application_id": 1, "author_id": 1, "text": "Співбесіду призначено на 10.12", "created_at": "2026-12-08T10:05:00Z"}
```
```http
POST /applications/1/comments   {"author_id": 1, "text": "   "}
422 Unprocessable Entity
{"detail": [{"loc": ["body", "text"], "msg": "Value error, text must not be blank", "type": "value_error"}]}
```
```http
POST /applications/99/comments  {"author_id": 1, "text": "Тест"}
404 Not Found
{"detail": {"code": "APPLICATION_NOT_FOUND", "message": "Заявку 99 не знайдено"}}
```

### 3.5 Частковий PATCH — атомарність
```http
PATCH /applications/1   {"applicant_phone": "+380671112233", "applicant_email": null}
422 Unprocessable Entity    # applicant_phone НЕ змінено (requirements §5)
```
