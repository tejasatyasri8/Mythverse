from typing import Literal

from pydantic import BaseModel, Field, field_validator


class HistoryItem(BaseModel):
    # Only user/assistant roles are accepted: a client must not be able
    # to inject its own "system" message into the LLM prompt.
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)

    mode: Literal["single", "compare"] = "single"

    # Single scripture
    religion: str | None = None
    holy_book: str | None = None

    # Compare scriptures
    first_religion: str | None = None
    first_book: str | None = None

    second_religion: str | None = None
    second_book: str | None = None

    history: list[HistoryItem] = Field(default_factory=list, max_length=20)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Message cannot be empty")

        return value


class SourceMetadata(BaseModel):
    religion: str | None = None
    book: str | None = None
    chapter: int | str | None = None
    verse: int | str | None = None
    reference: str | None = None


class Source(BaseModel):
    text: str
    metadata: SourceMetadata
    score: float | None = None


class ChatResponse(BaseModel):
    reply: str
    sources: list[Source] = Field(default_factory=list)
