"""FastAPI application factory and HTTP routes.

Routes are plain ``def`` functions (run in the threadpool) because the data
layer uses blocking ``sqlite3``. Domain exceptions from
:mod:`roombook.repository` are mapped to JSON error responses here. Request
bodies are never logged.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from roombook import db, repository
from roombook.repository import ConflictError, DomainValidationError, NotFoundError
from roombook.schemas import Booking, BookingCreate, Room, RoomCreate
from roombook.timeutil import parse_aware, parse_day, to_us

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

_INTERNAL_ERROR = {"detail": "Internal server error"}


class SecurityHeadersMiddleware:
    """Add security headers to every response and turn crashes into JSON 500s.

    Unhandled exceptions are caught here (inside Starlette's
    ``ServerErrorMiddleware``) so that 500 responses still carry the security
    headers and the JSON ``{"detail": ...}`` shape.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._raw_headers = [
            (name.lower().encode("latin-1"), value.encode("latin-1"))
            for name, value in SECURITY_HEADERS.items()
        ]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                names = {name for name, _ in self._raw_headers}
                headers = [
                    (k, v) for k, v in message.get("headers", []) if k.lower() not in names
                ]
                message["headers"] = headers + self._raw_headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope.get("path"))
            if started:
                raise
            response = JSONResponse(_INTERNAL_ERROR, status_code=500)
            await response(scope, receive, send_with_headers)


def _error(status_code: int, detail: Any) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status_code)


def _validation_detail(errors: Any) -> list[dict[str, Any]]:
    """Reduce pydantic errors to JSON-safe ``{loc, msg, type}`` entries."""
    detail: list[dict[str, Any]] = []
    for err in errors:
        loc = [part if isinstance(part, (str, int)) else str(part) for part in err.get("loc", ())]
        detail.append({"loc": loc, "msg": str(err.get("msg", "")), "type": str(err.get("type", ""))})
    return detail


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    def _not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return _error(status.HTTP_404_NOT_FOUND, str(exc) or "Not found")

    @app.exception_handler(ConflictError)
    def _conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        return _error(status.HTTP_409_CONFLICT, str(exc) or "Conflict")

    @app.exception_handler(DomainValidationError)
    def _domain_invalid(_request: Request, exc: DomainValidationError) -> JSONResponse:
        return _error(422, str(exc) or "Invalid request")

    @app.exception_handler(RequestValidationError)
    def _request_invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, _validation_detail(exc.errors()))

    @app.exception_handler(Exception)
    def _unhandled(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(_INTERNAL_ERROR, status_code=500)


def _query_error(name: str, msg: str, value: Any = None) -> RequestValidationError:
    return RequestValidationError(
        [{"loc": ("query", name), "msg": msg, "type": "value_error", "input": value}]
    )


def create_app(db_path: str | os.PathLike[str] = "roombook.db") -> FastAPI:
    """Build the application, creating the database schema if needed."""
    db.init_db(db_path)

    app = FastAPI(title="Roombook")
    app.state.db_path = db_path
    app.add_middleware(SecurityHeadersMiddleware)
    _register_exception_handlers(app)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        index_file = STATIC_DIR / "index.html"
        if not index_file.is_file():
            return _error(status.HTTP_404_NOT_FOUND, "Not Found")
        return FileResponse(index_file, media_type="text/html")

    # ----------------------------------------------------------------- rooms

    @app.post("/api/rooms", response_model=Room, status_code=status.HTTP_201_CREATED)
    def create_room(payload: RoomCreate) -> dict[str, Any]:
        return repository.create_room(db_path, payload.name, payload.capacity)

    @app.get("/api/rooms", response_model=list[Room])
    def list_rooms() -> list[dict[str, Any]]:
        return repository.list_rooms(db_path)

    # -------------------------------------------------------------- bookings

    @app.post("/api/bookings", response_model=Booking, status_code=status.HTTP_201_CREATED)
    def create_booking(payload: BookingCreate) -> dict[str, Any]:
        return repository.create_booking(db_path, payload)

    @app.get("/api/bookings", response_model=list[Booking])
    def list_bookings(
        room_id: Annotated[int | None, Query()] = None,
        date: Annotated[str | None, Query()] = None,
    ) -> list[dict[str, Any]]:
        day = None
        if date is not None:
            try:
                day = parse_day(date)
            except ValueError as exc:
                raise _query_error("date", str(exc), date) from None
        return repository.list_bookings(db_path, room_id=room_id, day=day)

    @app.delete(
        "/api/bookings/{booking_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
    )
    def delete_booking(booking_id: int) -> Response:
        repository.delete_booking(db_path, booking_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # ---------------------------------------------------------- availability

    @app.get("/api/availability", response_model=list[Room])
    def availability(
        start: Annotated[str, Query()],
        end: Annotated[str, Query()],
        capacity: Annotated[int, Query(ge=1)] = 1,
    ) -> list[dict[str, Any]]:
        instants = {}
        for name, value in (("start", start), ("end", end)):
            try:
                instants[name] = to_us(parse_aware(value))
            except ValueError as exc:
                raise _query_error(name, str(exc), value) from None
        if instants["end"] <= instants["start"]:
            raise _query_error("end", "end must be after start", end)
        return repository.available_rooms(
            db_path, instants["start"], instants["end"], capacity
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR, check_dir=False), name="static")

    return app
