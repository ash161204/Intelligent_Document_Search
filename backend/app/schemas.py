"""Request and response shapes. Validation happens here, before any business logic."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints


def _no_nul(text: str) -> str:
    if "\x00" in text:  # Postgres can't store it
        raise ValueError("contains an invalid character")
    return text


class SignUp(BaseModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    password: str = Field(min_length=8, max_length=128)


class LogIn(BaseModel):
    email: Annotated[str, Field(max_length=254), AfterValidator(_no_nul)]
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: int
    email: str | None  # None: a guest


class Sample(BaseModel):
    """Set for the manuals everyone can use."""

    credit: str
    source: str | None
    examples: list[str]


class ManualOut(BaseModel):
    id: UUID
    title: str
    page_count: int
    status: Literal["processing", "ready", "failed"]
    error: str | None
    created_at: datetime
    sample: Sample | None


class Rename(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), AfterValidator(_no_nul)]


class SearchIn(BaseModel):
    query: str = Field(max_length=1000)


class PageResult(BaseModel):
    page: int
    heading: str
    text: str
    match: Literal["strong", "possible", "weak"]
    matched_words: list[str]


class SearchOut(BaseModel):
    results: list[PageResult]


class MessageIn(BaseModel):
    text: str = Field(max_length=1000)


class Source(BaseModel):
    page: int
    heading: str
    text: str


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    kind: str | None = None
    quick_replies: list[str] = []
    sources: list[Source] = []


class ChatOut(BaseModel):
    id: UUID
    messages: list[Message]


class Health(BaseModel):
    status: str
    guided_help: bool
