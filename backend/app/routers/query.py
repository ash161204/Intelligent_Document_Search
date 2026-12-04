from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app import config, repository
from app.db import connect, get_conn
from app.errors import AppError
from app.schemas import QueryRequest, QueryResponse
from app.search.engine import engine
from app.services import search as search_service

router = APIRouter(tags=["search"])


@router.post("/query", response_model=QueryResponse, summary="Natural-language question")
def natural_language_query(conn: Annotated[sqlite3.Connection, Depends(get_conn)], req: QueryRequest):
    return search_service.natural_language_query(conn, req)


@router.get("/health", tags=["health"])
def health():
    try:
        conn = connect()
        try:
            repository.ping(conn)
            n_docs = repository.count(conn)
        finally:
            conn.close()
    except AppError as e:
        return JSONResponse(status_code=503, content={"error": {"code": e.code, "message": e.message}})
    return {"status": "ok", "db": "ok", "documents": n_docs, "semantic": engine.semantic_status,
            "llm": config.llm_enabled()}
