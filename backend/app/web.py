"""The whole site in one server, for production: the built website at /, the API at /api.

In development, Vite does this job instead (see frontend/vite.config.ts).
"""

from __future__ import annotations

from pathlib import PurePath

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import Response
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app import config
from app.main import app as api
from app.main import lifespan

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


class Website(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as e:
            if e.status_code != 404 or PurePath(path).suffix:
                raise
            response = await super().get_response("index.html", scope)  # a page address such as /manuals/...
        response.headers.update(HEADERS)
        # Vite puts a hash in the asset names, so those can be kept forever; the page itself must stay fresh.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if PurePath(path).parts[:1] == ("assets",) else "no-cache"
        return response


def build(website_dir) -> Starlette:
    # Only the website is compressed: compressing the API would hold back the live progress messages.
    return Starlette(lifespan=lifespan, routes=[
        Mount("/api", api),
        Mount("/", GZipMiddleware(Website(directory=website_dir, html=True))),
    ])


def site() -> Starlette:
    """Started with: uvicorn app.web:site --factory"""
    return build(config.WEBSITE_DIR)
