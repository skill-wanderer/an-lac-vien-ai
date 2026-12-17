from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

# Longer history messages are trimmed, not rejected: the bot's own answers can exceed this,
# and a 422 would break the conversation until the visitor resets it.
MAX_HISTORY_MESSAGE_CHARS = 4000


class Personality(str, Enum):
    """Available chatbot personalities."""

    thien_thu = "thien_thu"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"] = Field(..., description="Message role")
    content: str = Field(
        ..., max_length=50_000, description="Message content; only the first 4,000 characters are used"
    )

    @field_validator("content")
    @classmethod
    def _trim(cls, value: str) -> str:
        return value[:MAX_HISTORY_MESSAGE_CHARS]


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000, description="User question")
    domain: str | None = Field(
        None,
        max_length=253,
        description="Filter results to a single domain (e.g. 'example.com'). Use 'domains' for multiple.",
    )
    domains: list[Annotated[str, Field(max_length=253)]] | None = Field(
        None,
        max_length=20,
        description="Filter results to one or more domains (e.g. ['example.com', 'docs.example.com'])",
    )
    url: str | None = Field(
        None,
        max_length=2048,
        description="Filter results to one page: its exact URL as stored, not a prefix",
    )
    personality: Personality | None = Field(
        None,
        description="Optional chatbot personality: 'thien_thu' (Thiện Thư). Defaults to Thiện Thư when omitted.",
    )
    history: list[ChatMessage] = Field(
        default_factory=list,
        max_length=50,
        description="Previous conversation turns (oldest first); the model sees the latest 10",
    )


class Source(BaseModel):
    title: str
    url: str
    chunk_index: int
    total_chunks: int
    score: float


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]


class HealthResponse(BaseModel):
    status: str
    provider: str
    qdrant_connected: bool


class DomainListResponse(BaseModel):
    domains: list[str]
