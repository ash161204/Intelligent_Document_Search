"""Pydantic request/response models (validation happens here, before any business logic)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

_STRICT = ConfigDict(str_strip_whitespace=True, extra="forbid")


class DocumentCreate(BaseModel):
    model_config = _STRICT
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1, max_length=50_000)


class DocumentUpdate(BaseModel):
    model_config = _STRICT
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, min_length=1, max_length=500)
    content: str | None = Field(default=None, min_length=1, max_length=50_000)

    @model_validator(mode="after")
    def no_explicit_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null")
        return self


class DocumentOut(BaseModel):
    id: int
    name: str
    category: str
    description: str
    content: str
    created_at: str
    updated_at: str


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int


class SearchMode(str, Enum):
    keyword = "keyword"
    semantic = "semantic"
    hybrid = "hybrid"


class SearchResult(BaseModel):
    id: int
    name: str
    category: str
    description: str
    score: float
    relevance: float
    match_quality: str
    matched_terms: list[str]
    field_matches: dict[str, list[str]] = {}
    bm25_rank: int | None = None
    semantic_rank: int | None = None
    semantic_score: float | None = None
    rerank_score: float | None = None
    snippet: str = ""
    reason: str = ""


class SearchResponse(BaseModel):
    query: str
    mode: SearchMode
    total: int
    results: list[SearchResult]
    message: str | None = None
    notes: list[str] = []


class QueryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(max_length=1000)
    limit: int = Field(default=5, ge=1, le=20)
    category: str | None = None
    use_llm: bool | None = Field(default=None, description="None = use the LLM when an API key is configured")
    rerank: bool = False


class InterpretedQuery(BaseModel):
    keywords: list[str]
    rewritten_query: str | None = None
    category_hint: str | None = None
    mode: SearchMode


class QueryResponse(BaseModel):
    query: str
    interpreted_query: InterpretedQuery
    total: int
    results: list[SearchResult]
    answer: str | None = None
    message: str | None = None
    notes: list[str] = []
