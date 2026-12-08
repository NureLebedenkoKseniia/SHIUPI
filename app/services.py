"""Бізнес-правила (docs/requirements.md §4–§7). Кроки 2–6 порядку перевірок §6.2.

Сервіс не знає про HTTP: помилки передаються доменними винятками з кодом з каталогу §6.1.
"""

from datetime import UTC, datetime

from app import database
from app.schemas import ApplicationCreate

ACTIVE = ("SUBMITTED", "INTERVIEW", "APPROVED")
FINISHED = ("REJECTED", "ADOPTED", "CANCELLED")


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
