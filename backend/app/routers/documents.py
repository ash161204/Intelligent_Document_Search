from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app import repository
from app.db import get_conn
from app.schemas import DocumentCreate, DocumentList, DocumentOut, DocumentUpdate, SearchMode, SearchResponse
from app.services import documents as service
from app.services import search as search_service

router = APIRouter(prefix="/documents", tags=["documents"])
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


# Declared before /{doc_id} so "search" is never parsed as a document id.
@router.get("/search", response_model=SearchResponse, summary="Ranked search")
def search_documents(
    conn: Conn,
    q: Annotated[str | None, Query(description="Search text", max_length=1000)] = None,
    mode: SearchMode = SearchMode.keyword,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    category: str | None = None,
):
    return search_service.search(conn, q, mode, limit, category)


@router.get("/categories", response_model=list[str])
def list_categories(conn: Conn):
    return repository.categories(conn)


@router.get("", response_model=DocumentList)
def list_documents(
    conn: Conn,
    category: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = repository.list_page(conn, category, limit, offset)
    return {"items": items, "total": total}


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document(conn: Conn, payload: DocumentCreate):
    return service.create(conn, payload)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(conn: Conn, doc_id: int):
    return repository.get(conn, doc_id)


@router.patch("/{doc_id}", response_model=DocumentOut)
def update_document(conn: Conn, doc_id: int, payload: DocumentUpdate):
    return service.update(conn, doc_id, payload)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(conn: Conn, doc_id: int):
    service.delete(conn, doc_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
