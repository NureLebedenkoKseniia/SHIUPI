"""Бізнес-правила (docs/requirements.md §4–§7). Кроки 2–6 порядку перевірок §6.2.

Сервіс не знає про HTTP: помилки передаються доменними винятками з кодом з каталогу §6.1.
"""

from datetime import UTC, datetime

from app import database
from app.schemas import ApplicationCreate

ACTIVE = ("SUBMITTED", "INTERVIEW", "APPROVED")
FINISHED = ("REJECTED", "ADOPTED", "CANCELLED")
CONTACT_FIELDS = ("applicant_name", "applicant_phone", "applicant_email", "applicant_address")


class DomainError(Exception):
    status_code = 400

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class NotFound(DomainError):
    status_code = 404


class Forbidden(DomainError):
    status_code = 403


class Conflict(DomainError):
    status_code = 409


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def app_code(app_id: int) -> str:
    return f"APP-{app_id:03d}"


def to_dict(row) -> dict:
    data = dict(row)
    data["has_other_pets"] = bool(data["has_other_pets"])
    data = {"id": data.pop("id"), "code": app_code(row["id"]), **data}
    return data


def _load(conn, app_id: int):
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise NotFound("APPLICATION_NOT_FOUND", f"Заявку {app_id} не знайдено")
    return row


def _history(conn, app_id, event_type, source, actor_id, old, new, details=None, at=None):
    conn.execute(
        "INSERT INTO application_history (application_id, event_type, source, actor_id,"
        " old_value, new_value, details, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (app_id, event_type, source, actor_id, old, new, details, at or now()),
    )


def _active_email_taken(conn, email: str, exclude_id: int | None = None) -> bool:
    row = conn.execute(
        "SELECT id FROM applications WHERE applicant_email = ? AND status IN (?, ?, ?)"
        " AND id IS NOT ?",
        (email, *ACTIVE, exclude_id),
    ).fetchone()
    return row is not None


# --- Зріз A: створення й читання -------------------------------------------------


def list_volunteers(db: str) -> list[dict]:
    with database.reader(db) as conn:
        return [dict(r) for r in conn.execute("SELECT id, name FROM volunteers ORDER BY id")]


def list_cats(db: str) -> list[dict]:
    with database.reader(db) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM cats ORDER BY id")]


def create_application(db: str, data: ApplicationCreate) -> dict:
    with database.transaction(db) as conn:
        if data.cat_id is not None:
            cat = conn.execute(
                "SELECT code, availability FROM cats WHERE id = ?", (data.cat_id,)
            ).fetchone()
            if cat["availability"] != "AVAILABLE":
                raise Conflict("CAT_UNAVAILABLE", f"Кіт {cat['code']} недоступний для нової заявки")
        if _active_email_taken(conn, data.applicant_email):
            raise Conflict(
                "ACTIVE_APPLICATION_EXISTS", "У заявника вже є активна заявка з цією поштою"
            )
        ts = now()
        cur = conn.execute(
            "INSERT INTO applications (applicant_name, applicant_phone, applicant_email,"
            " applicant_address, animal_care_experience, animal_care_experience_details,"
            " has_other_pets, other_pets_details, applicant_comment, cat_id, status, priority,"
            " created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', 'NORMAL', ?, ?)",
            (
                data.applicant_name,
                data.applicant_phone,
                data.applicant_email,
                data.applicant_address,
                data.animal_care_experience,
                data.animal_care_experience_details,
                int(data.has_other_pets),
                data.other_pets_details,
                data.applicant_comment,
                data.cat_id,
                ts,
                ts,
            ),
        )
        app_id = cur.lastrowid
        _history(conn, app_id, "STATUS_CHANGED", "APPLICANT", None, None, "SUBMITTED", at=ts)
        return to_dict(_load(conn, app_id))


def get_application(db: str, app_id: int) -> dict:
    with database.reader(db) as conn:
        return to_dict(_load(conn, app_id))


# --- Зріз B: зміни й стани ------------------------------------------------------

# Матриця переходів §4.1: дозволені пари (поточний, новий). CANCELLED — лише заявник.
ALLOWED = {
    ("SUBMITTED", "INTERVIEW"),
    ("SUBMITTED", "REJECTED"),
    ("SUBMITTED", "CANCELLED"),
    ("INTERVIEW", "APPROVED"),
    ("INTERVIEW", "REJECTED"),
    ("INTERVIEW", "CANCELLED"),
    ("APPROVED", "ADOPTED"),
    ("APPROVED", "REJECTED"),
}


def _check_actor(row, actor_id: int) -> None:
    """Контекст V-O (заявка призначена іншому) -> 403 (§4.2)."""
    assigned = row["assigned_volunteer_id"]
    if assigned is not None and assigned != actor_id:
        raise Forbidden("ACTOR_NOT_ALLOWED", "Заявка призначена іншому волонтеру")


def update_contacts(db: str, app_id: int, changes: dict) -> dict:
    with database.transaction(db) as conn:
        row = _load(conn, app_id)
        changed = {k: v for k, v in changes.items() if row[k] != v}
        if not changed:
            return to_dict(row)
        if row["status"] not in ("SUBMITTED", "INTERVIEW"):
            raise Conflict("CONTACTS_LOCKED", "Контакти можна змінювати лише у SUBMITTED/INTERVIEW")
        if "applicant_email" in changed and _active_email_taken(
            conn, changed["applicant_email"], exclude_id=app_id
        ):
            raise Conflict(
                "ACTIVE_APPLICATION_EXISTS", "Ця пошта вже використана в іншій активній заявці"
            )
        merged = {key: changed.get(key, row[key]) for key in CONTACT_FIELDS}
        conn.execute(
            "UPDATE applications SET applicant_name = ?, applicant_phone = ?,"
            " applicant_email = ?, applicant_address = ?, updated_at = ? WHERE id = ?",
            (*(merged[key] for key in CONTACT_FIELDS), now(), app_id),
        )
        return to_dict(_load(conn, app_id))


def change_status(db: str, app_id: int, status: str, actor_id: int | None, reason: str | None):
    with database.transaction(db) as conn:
        row = _load(conn, app_id)
        if status == "CANCELLED":
            if actor_id is not None:
                raise Forbidden("ACTOR_NOT_ALLOWED", "Скасувати заявку може лише заявник")
            source = "APPLICANT"
        else:
            _check_actor(row, actor_id)
            source = "VOLUNTEER"
        current = row["status"]
        if current == status:
            return to_dict(row)
        if (current, status) not in ALLOWED:
            raise Conflict("INVALID_TRANSITION", f"Перехід {current} → {status} не дозволено")
        if status == "ADOPTED" and row["cat_id"] is None:
            raise Conflict("CAT_REQUIRED", "Для ADOPTED заявка повинна мати кота")

        ts = now()
        conn.execute(
            "UPDATE applications SET status = ?, updated_at = ?,"
            " rejection_reason = CASE WHEN ? = 'REJECTED' THEN ? ELSE rejection_reason END,"
            " cancellation_reason = CASE WHEN ? = 'CANCELLED' THEN ? ELSE cancellation_reason END"
            " WHERE id = ?",
            (status, ts, status, reason, status, reason, app_id),
        )
        _history(conn, app_id, "STATUS_CHANGED", source, actor_id, current, status, reason, ts)
        if status == "ADOPTED":
            _adoption_cascade(conn, row, ts)
        return to_dict(_load(conn, app_id))


def _adoption_cascade(conn, row, ts: str) -> None:
    """§4.3: кіт -> UNAVAILABLE, інші активні заявки на нього -> REJECTED (SYSTEM)."""
    cat = conn.execute("SELECT code FROM cats WHERE id = ?", (row["cat_id"],)).fetchone()
    conn.execute("UPDATE cats SET availability = 'UNAVAILABLE' WHERE id = ?", (row["cat_id"],))
    reason = (
        f"Автоматичне відхилення: кота {cat['code']} прилаштовано за заявкою "
        f"{app_code(row['id'])}"
    )
    others = conn.execute(
        "SELECT id, status FROM applications WHERE cat_id = ? AND id != ? AND status IN (?, ?, ?)"
        " ORDER BY id",
        (row["cat_id"], row["id"], *ACTIVE),
    ).fetchall()
    for other in others:
        conn.execute(
            "UPDATE applications SET status = 'REJECTED', rejection_reason = ?, updated_at = ?"
            " WHERE id = ?",
            (reason, ts, other["id"]),
        )
        _history(conn, other["id"], "STATUS_CHANGED", "SYSTEM", None, other["status"],
                 "REJECTED", reason, ts)


def take(db: str, app_id: int, actor_id: int) -> dict:
    with database.transaction(db) as conn:
        row = _load(conn, app_id)
        assigned = row["assigned_volunteer_id"]
        if assigned == actor_id:
            return to_dict(row)
        if assigned is not None:
            raise Conflict("ALREADY_ASSIGNED", "Заявку вже взяв інший волонтер")
        if row["status"] in FINISHED:
            raise Conflict("APPLICATION_FINISHED", "Заявку завершено — операції недоступні")
        ts = now()
        cur = conn.execute(
            "UPDATE applications SET assigned_volunteer_id = ?, updated_at = ?"
            " WHERE id = ? AND assigned_volunteer_id IS NULL",
            (actor_id, ts, app_id),
        )
        if cur.rowcount != 1:
            raise Conflict("ALREADY_ASSIGNED", "Заявку вже взяв інший волонтер")
        _history(conn, app_id, "ASSIGNED", "VOLUNTEER", actor_id, None, str(actor_id), at=ts)
        return to_dict(_load(conn, app_id))


def change_priority(db: str, app_id: int, priority: str, actor_id: int) -> dict:
    with database.transaction(db) as conn:
        row = _load(conn, app_id)
        _check_actor(row, actor_id)
        if row["priority"] == priority:
            return to_dict(row)
        if row["status"] in FINISHED:
            raise Conflict("APPLICATION_FINISHED", "Заявку завершено — операції недоступні")
        ts = now()
        conn.execute(
            "UPDATE applications SET priority = ?, updated_at = ? WHERE id = ?",
            (priority, ts, app_id),
        )
        _history(conn, app_id, "PRIORITY_CHANGED", "VOLUNTEER", actor_id, row["priority"],
                 priority, at=ts)
        return to_dict(_load(conn, app_id))


def get_history(db: str, app_id: int) -> list[dict]:
    with database.reader(db) as conn:
        _load(conn, app_id)
        rows = conn.execute(
            "SELECT id, application_id, event_type, source, old_value, new_value, details,"
            " created_at FROM application_history WHERE application_id = ? ORDER BY id",
            (app_id,),
        )
        return [dict(r) for r in rows]


# --- Зріз C: коментарі -----------------------------------------------------------


def add_comment(db: str, app_id: int, author_id: int, text: str) -> dict:
    with database.transaction(db) as conn:
        row = _load(conn, app_id)
        if row["assigned_volunteer_id"] != author_id:
            raise Forbidden(
                "ACTOR_NOT_ALLOWED", "Коментар може додати лише призначений волонтер"
            )
        cur = conn.execute(
            "INSERT INTO application_comments (application_id, author_id, text, created_at)"
            " VALUES (?, ?, ?, ?)",
            (app_id, author_id, text, now()),
        )
        comment = conn.execute(
            "SELECT * FROM application_comments WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(comment)


def list_comments(db: str, app_id: int) -> list[dict]:
    with database.reader(db) as conn:
        _load(conn, app_id)
        rows = conn.execute(
            "SELECT * FROM application_comments WHERE application_id = ? ORDER BY id", (app_id,)
        )
        return [dict(r) for r in rows]


# --- Зріз D: фільтри --------------------------------------------------------------
# Чисті предикати: value=None означає «не фільтрувати», інакше — точне порівняння.
# Не змінюють вхід і не звертаються до БД.


def matches_status(application: dict, value: str | None) -> bool:
  if value is None:
    return True
  return application["status"] == value


def matches_priority(application: dict, value: str | None) -> bool:
    return value is None or application["priority"] == value


def matches_group(application: dict, value: str | None) -> bool:
    if value is None:
        return True
    return application["status"] in (ACTIVE if value == "active" else FINISHED)


def list_applications(
    db: str, status: str | None = None, priority: str | None = None, group: str | None = None
) -> list[dict]:
    with database.reader(db) as conn:
        rows = [to_dict(r) for r in conn.execute("SELECT * FROM applications ORDER BY id")]
    return [
        a
        for a in rows
        if matches_status(a, status) and matches_priority(a, priority) and matches_group(a, group)
    ]
