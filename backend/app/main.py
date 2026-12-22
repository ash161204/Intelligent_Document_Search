"""TechFix API."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import FastAPI, File, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from psycopg_pool import PoolTimeout

from app import auth, chats, config, db, manuals
from app.auth import Conn, SessionCookie, User
from app.errors import AppError, DatabaseUnavailable, UploadTooLarge
from app.schemas import ChatOut, Health, LogIn, ManualOut, MessageIn, Rename, SearchIn, SearchOut, SignUp, UserOut
from app.search import service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.open_pool()
    manuals.start_worker()
    yield
    manuals.stop_worker()
    db.close_pool()


app = FastAPI(title="TechFix API", version="2.0.0", lifespan=lifespan,
              description="Upload a product manual and find the page that solves your problem.")


def _error(e: AppError) -> JSONResponse:
    return JSONResponse(status_code=e.status_code, content={"error": {"code": e.code, "message": e.message}})


@app.exception_handler(AppError)
async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return _error(exc)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
async def handle_database_down(_: Request, exc: Exception) -> JSONResponse:
    logger.error("database problem: %s", exc)
    return _error(DatabaseUnavailable())


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled error", exc_info=exc)
    return _error(AppError("Something went wrong."))


@app.get("/health", response_model=Health, tags=["health"])
def health(conn: Conn):
    conn.execute("SELECT 1")
    return {"status": "ok", "guided_help": config.llm_enabled()}


# --- accounts ---------------------------------------------------------------------------------


def _set_cookie(response: Response, token: str) -> None:
    # SameSite=Lax: other websites can't make the browser send this cookie with a POST or DELETE.
    response.set_cookie(config.COOKIE_NAME, token, max_age=config.SESSION_DAYS * 86400, httponly=True,
                        secure=config.COOKIE_SECURE, samesite="lax", path="/")


def _address(request: Request) -> str:
    """The visitor's address. In a list, the proxy adds it last; anything before that was sent by the visitor and can be made up."""
    if config.CLIENT_IP_HEADER and (chain := request.headers.get(config.CLIENT_IP_HEADER)):
        return chain.rsplit(",", 1)[-1].strip()
    return request.client.host if request.client else ""


@app.post("/auth/signup", response_model=UserOut, status_code=201, tags=["accounts"])
def sign_up(conn: Conn, body: SignUp, response: Response, techfix_session: SessionCookie = None):
    user = auth.sign_up(conn, body.email, body.password, techfix_session)
    _set_cookie(response, auth.start_session(conn, user))
    return user


@app.post("/auth/guest", response_model=UserOut, status_code=201, tags=["accounts"], summary="Try the site without signing up")
def start_as_guest(conn: Conn, request: Request, response: Response):
    user = auth.add_guest(conn, _address(request))
    _set_cookie(response, auth.start_session(conn, user))
    return user


@app.post("/auth/login", response_model=UserOut, tags=["accounts"])
def log_in(conn: Conn, body: LogIn, request: Request, response: Response):
    user = auth.log_in(conn, body.email.strip(), body.password, _address(request))
    _set_cookie(response, auth.start_session(conn, user))
    return user


@app.post("/auth/logout", status_code=204, tags=["accounts"])
def log_out(conn: Conn, response: Response, techfix_session: SessionCookie = None):
    if techfix_session:
        auth.end_session(conn, techfix_session)
    response.delete_cookie(config.COOKIE_NAME, path="/")


@app.get("/auth/me", response_model=UserOut, tags=["accounts"])
def me(user: User):
    return user


@app.delete("/auth/me", status_code=204, tags=["accounts"], summary="Delete the account and everything in it")
def delete_account(conn: Conn, user: User, response: Response):
    conn.execute("DELETE FROM users WHERE id = %s", (user["id"],))
    response.delete_cookie(config.COOKIE_NAME, path="/")


# --- manuals ----------------------------------------------------------------------------------


@app.get("/manuals", response_model=list[ManualOut], tags=["manuals"])
def list_manuals(conn: Conn, user: User):
    return manuals.list_all(conn, user["id"])


@app.post("/manuals", response_model=ManualOut, status_code=201, tags=["manuals"])
def upload_manual(conn: Conn, user: User, file: Annotated[UploadFile, File()]):
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise UploadTooLarge(f"This file is too large. The limit is {config.MAX_UPLOAD_MB} MB.")
    return manuals.add(conn, user, file.filename or "", data)


@app.get("/manuals/{manual_id}", response_model=ManualOut, tags=["manuals"])
def get_manual(conn: Conn, user: User, manual_id: UUID):
    return manuals.get(conn, user["id"], manual_id)


@app.patch("/manuals/{manual_id}", response_model=ManualOut, tags=["manuals"])
def rename_manual(conn: Conn, user: User, manual_id: UUID, body: Rename):
    return manuals.rename(conn, user["id"], manual_id, body.title)


@app.delete("/manuals/{manual_id}", status_code=204, tags=["manuals"])
def delete_manual(conn: Conn, user: User, manual_id: UUID):
    manuals.delete(conn, user["id"], manual_id)


@app.get("/manuals/{manual_id}/pages/{number}", tags=["manuals"], response_class=Response,
         responses={200: {"content": {"image/webp": {}}}})
def page_picture(conn: Conn, user: User, manual_id: UUID, number: int):
    return Response(manuals.page_image(conn, user["id"], manual_id, number), media_type="image/webp",
                    headers={"Cache-Control": "private, max-age=3600"})


@app.post("/manuals/{manual_id}/search", response_model=SearchOut, tags=["search"])
def search_manual(conn: Conn, user: User, manual_id: UUID, body: SearchIn):
    manuals.get(conn, user["id"], manual_id, ready=True)
    return {"results": service.search(conn, manual_id, body.query)}


# --- guided help ------------------------------------------------------------------------------


def _lines(stream) -> StreamingResponse:
    return StreamingResponse(stream, media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/manuals/{manual_id}/chats", tags=["guided help"], summary="Describe a problem; streams progress, then the first step")
def start_chat(conn: Conn, user: User, manual_id: UUID, body: MessageIn):
    return _lines(chats.begin(conn, user, manual_id, body.text))


@app.get("/chats/{chat_id}", response_model=ChatOut, tags=["guided help"])
def get_chat(conn: Conn, user: User, chat_id: UUID):
    return chats.get(conn, user["id"], chat_id)


@app.post("/chats/{chat_id}/messages", tags=["guided help"], summary="Reply; streams progress, then the next step")
def continue_chat(conn: Conn, user: User, chat_id: UUID, body: MessageIn):
    chat = chats.get(conn, user["id"], chat_id)
    return _lines(chats.begin(conn, user, chat["manual_id"], body.text, chat))