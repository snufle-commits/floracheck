"""Проверка данных форм веб-панели (pydantic, строгий режим).

Принцип — белый список: поле принимается, только если целиком подходит под разрешённый формат.
Лишние поля и неверные типы (число вместо строки и т. п.) отклоняются; значения из запроса
никогда не возвращаются в тексте ошибки.
"""

import re
import unicodedata
from typing import Literal

from pydantic import (BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, field_validator,
                      model_validator)

from .whatsapp import normalize_phone

USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
_L = "A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі"  # латиница, кириллица и казахские буквы
FULL_NAME = re.compile(rf"[{_L}]+(?:(?:[ '’-]|\. ?)[{_L}]+)*\.?")

# Самые частые пароли из утечек — их подбирают первыми
COMMON_PASSWORDS = {
    "password", "password1", "password123", "passw0rd", "p@ssw0rd", "12345678", "123456789",
    "1234567890", "0123456789", "87654321", "11111111", "00000000", "qwerty12", "qwerty123",
    "qwertyuiop", "1q2w3e4r", "1q2w3e4r5t", "zaq12wsx", "123qweasd", "qwe123qwe", "asdfghjkl",
    "iloveyou", "iloveyou1", "admin123", "admin1234", "administrator", "letmein1", "welcome1",
    "abc12345", "abcd1234", "aa123456", "йцукен123", "пароль123", "qwerty1234", "florist1",
    "flowers1", "flowers123", "flowercheck", "flowercheck1", "florachek1", "kazakhstan1",
}


class FieldErrors(Exception):
    """Ошибки по полям формы: {"username": "Логин уже занят", ...}."""

    def __init__(self, fields: dict[str, str]):
        super().__init__(fields)
        self.fields = fields


def _messages(error: ValidationError) -> dict[str, str]:
    result: dict[str, str] = {}
    for e in error.errors(include_input=False, include_url=False):
        field = str(e["loc"][0]) if e["loc"] else "_"
        if field in result:
            continue
        kind, ctx = e["type"], e.get("ctx") or {}
        if kind == "value_error":
            message = str(ctx.get("error", "Неверное значение"))
        elif kind == "missing":
            message = "Обязательное поле"
        elif kind == "string_too_short":
            message = f"Не короче {ctx.get('min_length')} символов"
        elif kind == "string_too_long":
            message = f"Не длиннее {ctx.get('max_length')} символов"
        elif kind == "literal_error":
            message = "Выберите значение из списка"
        elif kind == "extra_forbidden":
            message = "Неизвестное поле"
        elif kind.endswith("_type"):
            message = "Неверный тип значения"
        else:
            message = "Неверное значение"
        result[field] = message
    return result


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise FieldErrors({"_": "Ожидается JSON-объект"})
        try:
            return cls.model_validate(data)
        except ValidationError as e:
            raise FieldErrors(_messages(e)) from None


def _clean_login(value):
    return value.strip().lower() if isinstance(value, str) else value


class RegisterIn(Form):
    full_name: str = Field(min_length=2, max_length=80)
    username: str = Field(min_length=3, max_length=32)
    phone: str | None = Field(default=None, max_length=25)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["florist", "manager", "admin"]

    @field_validator("full_name", mode="before")
    @classmethod
    def _norm_name(cls, v):
        return " ".join(unicodedata.normalize("NFC", v).split()) if isinstance(v, str) else v

    @field_validator("full_name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        if not FULL_NAME.fullmatch(v):
            raise ValueError("Только буквы, пробел, дефис и апостроф")
        return v

    _norm_username = field_validator("username", mode="before")(_clean_login)

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        if not USERNAME.fullmatch(v):
            raise ValueError("Латинские буквы, цифры, точка, дефис и _; начинается с буквы или цифры")
        return v

    @field_validator("phone", mode="before")
    @classmethod
    def _norm_phone(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("phone")
    @classmethod
    def _check_phone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not re.fullmatch(r"\+?[\d\s()\-]{10,25}", v) or not (digits := normalize_phone(v)):
            raise ValueError("Номер в формате +7 7XX XXX XX XX")
        return "+" + digits

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str, info: ValidationInfo) -> str:
        lower = v.lower()
        if not re.search(r"[^\W\d_]", v) or not re.search(r"\d", v):
            raise ValueError("Нужны хотя бы одна буква и одна цифра")
        if lower in COMMON_PASSWORDS or len(set(v)) < 4:
            raise ValueError("Слишком простой пароль — его подберут первым")
        username = info.data.get("username")
        if username and username in lower:
            raise ValueError("Пароль не должен содержать логин")
        return v


class LoginIn(Form):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)

    _norm_username = field_validator("username", mode="before")(_clean_login)


_STATUS = Literal["new", "assembling", "ready", "courier", "done", "cancelled"]


class StatusChange(Form):
    status: _STATUS
    expected: _STATUS  # статус, который видел сотрудник: если заказ уже передвинули — конфликт


class PaidChange(Form):
    paid: bool


class AnalyzeIn(Form):
    period: Literal["today", "7", "30", "90", "all"] = "30"
    lang: Literal["ru", "kk", "en"] = "ru"  # язык ответа модели


class UserPatch(Form):
    role: Literal["florist", "manager", "admin"] | None = None
    status: Literal["active", "blocked"] | None = None

    @model_validator(mode="after")
    def _something(self):
        if self.role is None and self.status is None:
            raise ValueError("Укажите роль или статус")
        return self
