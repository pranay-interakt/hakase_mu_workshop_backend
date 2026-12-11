"""Hakase Workshop: the API.

Two kinds of people use it. The instructor signs in with an email and
password and runs sessions. Students join a session with its code and their
name, and get a token for that session only. The pages (the frontend, a
separate app) ask this API for everything, every two seconds for the live
state; every calculation happens here.

A student is never sent a right answer before the instructor reveals it or
they reach it themselves.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .api import admin, public, student
from .api.deps import Context, Limiter
from .config import Settings
from .db import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    ctx = Context(db=Database(settings.db_path), settings=settings, limiter=Limiter())
    app = FastAPI(title="Hakase Workshop API", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    app.state.db = ctx.db

    if settings.origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["content-type", "x-student"],
        )

    @app.exception_handler(HTTPException)
    def _http(_: Request, error: HTTPException) -> JSONResponse:
        detail = error.detail if isinstance(error.detail, dict) else {"message": str(error.detail)}
        return JSONResponse(detail, status_code=error.status_code, headers=getattr(error, "headers", None))

    @app.exception_handler(RequestValidationError)
    def _invalid(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"message": "Something in that request is not right. Check it and try again."}, status_code=422)

    @app.middleware("http")
    async def _headers(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.include_router(public.router(ctx))
    app.include_router(student.router(ctx))
    app.include_router(admin.router(ctx))
    return app
