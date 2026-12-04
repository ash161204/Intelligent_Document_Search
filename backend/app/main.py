from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.db import init_db
from app.errors import AppError
from app.routers import documents, query
from app.search.engine import engine
from app.seed import seed_if_empty

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()
        if config.SEED_ON_STARTUP:
            seed_if_empty()
    except AppError as e:
        logger.error("starting without a database: %s", e.message)  # requests will return 503
    engine.warm_up_async()
    yield


app = FastAPI(
    title="Document Intelligence & Search API",
    version="1.0.0",
    description="Store documents and find the most relevant ones with keyword, semantic or hybrid ranking.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(documents.router)
app.include_router(query.router)


@app.exception_handler(AppError)
async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message}})


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Something went wrong."}})
