"""Схеми вхідних даних (docs/requirements.md §3, крок 1 у §6.2).

Загальні правила: невідоме поле -> 422; типи суворі; переліки чутливі до регістру;
рядки обрізаються до перевірки довжини.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.database import CAT_IDS, VOLUNTEER_IDS

Status = Literal["SUBMITTED", "INTERVIEW", "APPROVED", "ADOPTED", "REJECTED", "CANCELLED"]
Priority = Literal["NORMAL", "HIGH"]
Experience = Literal["NONE", "GENERAL", "CATS"]
Group = Literal["active", "finished"]

PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

STRICT = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

Name = Field(min_length=2, max_length=100)
Address = Field(min_length=5, max_length=300)


def _phone(value: str) -> str:
    if not PHONE_RE.fullmatch(value):
        raise ValueError("phone must match ^\\+?[0-9]{10,15}$")
    return value


def _email(value: str) -> str:
    value = value.lower()
    if len(value) > 254 or not EMAIL_RE.fullmatch(value):
        raise ValueError("invalid email")
    return value


def _volunteer(value: int | None) -> int | None:
    if value is not None and value not in VOLUNTEER_IDS:
        raise ValueError("unknown volunteer")
    return value


class ApplicationCreate(BaseModel):
    model_config = STRICT

    applicant_name: str = Name
    applicant_phone: str
    applicant_email: str
    applicant_address: str = Address
    animal_care_experience: Experience
    animal_care_experience_details: str = Field(default="", max_length=1000)
    has_other_pets: bool
    other_pets_details: str = Field(default="", max_length=1000)
    applicant_comment: str = Field(default="", max_length=1000)
    cat_id: int | None = None

    _check_phone = field_validator("applicant_phone")(_phone)
    _check_email = field_validator("applicant_email")(_email)

    @field_validator("cat_id")
    @classmethod
    def _known_cat(cls, value: int | None) -> int | None:
        if value is not None and value not in CAT_IDS:
            raise ValueError("unknown cat")
        return value

    @model_validator(mode="after")
    def _pets_details(self) -> "ApplicationCreate":
        if not self.has_other_pets and self.other_pets_details:
            raise ValueError("other_pets_details must be empty when has_other_pets is false")
        return self


class ContactsPatch(BaseModel):
    """Часткове редагування контактів (requirements §5): відсутнє поле не змінюється,
    null заборонений, порожнє тіло заборонене."""

    model_config = STRICT

    applicant_name: str | None = Field(default=None, min_length=2, max_length=100)
    applicant_phone: str | None = None
    applicant_email: str | None = None
    applicant_address: str | None = Field(default=None, min_length=5, max_length=300)

    @field_validator("applicant_name", "applicant_phone", "applicant_email", "applicant_address")
    @classmethod
    def _not_null(cls, value: str | None, info) -> str | None:
        if value is None:
            raise ValueError("null is not allowed")
        if info.field_name == "applicant_phone":
            return _phone(value)
        if info.field_name == "applicant_email":
            return _email(value)
        return value

    @model_validator(mode="after")
    def _not_empty(self) -> "ContactsPatch":
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self

    def changes(self) -> dict:
        return {name: getattr(self, name) for name in self.model_fields_set}


class StatusChange(BaseModel):
    model_config = STRICT

    status: Status
    actor_id: int | None = None
    reason: str | None = Field(default=None, max_length=500)

    _check_actor = field_validator("actor_id")(_volunteer)

    @model_validator(mode="after")
    def _rules(self) -> "StatusChange":
        if self.status != "CANCELLED" and self.actor_id is None:
            raise ValueError("actor_id is required for this status")
        if self.reason is not None and self.status not in ("REJECTED", "CANCELLED"):
            raise ValueError("reason is allowed only for REJECTED and CANCELLED")
        if self.reason == "":
            self.reason = None
        return self


class Take(BaseModel):
    model_config = STRICT

    actor_id: int

    _check_actor = field_validator("actor_id")(_volunteer)


class PriorityChange(BaseModel):
    model_config = STRICT

    priority: Priority
    actor_id: int

    _check_actor = field_validator("actor_id")(_volunteer)


class CommentCreate(BaseModel):
    model_config = STRICT

    author_id: int
    text: str = Field(max_length=2000)

    _check_author = field_validator("author_id")(_volunteer)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("text must not be blank")
        return value
