"""Suma API — plain-language money tracking for self-employed households.
Run:  uvicorn app.main:app --reload  (from backend/)"""

from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
import logging
from sqlalchemy import text
from .config import settings
from .database import get_db

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from .database import require_current_schema, engine
from .routers import auth, capture, dashboard, export, review, transactions


logger = logging.getLogger("suma")


def production_checks():
    if not settings.production:
        return
    origin = urlsplit(settings.public_url)
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.username
        or origin.password
        or origin.path not in {"", "/"}
        or origin.query
        or origin.fragment
        or origin.hostname.endswith(".example.org")
    ):
        raise RuntimeError("Configure the public HTTPS origin")
    if not all(
        [
            settings.smtp_host,
            settings.smtp_user,
            settings.smtp_password,
            settings.mail_from,
        ]
    ):
        raise RuntimeError("Configure account mail")
    if (
        engine.dialect.name != "sqlite"
        or not Path(engine.url.database or "").is_absolute()
        or not Path(settings.upload_dir).is_absolute()
    ):
        raise RuntimeError("Configure absolute SQLite and upload paths")


@asynccontextmanager
async def lifespan(app):
    production_checks()
    require_current_schema(engine)
    yield


app = FastAPI(
    title="Suma",
    version="0.1.0",
    lifespan=lifespan,
    openapi_url=None if settings.production else "/openapi.json",
)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Keep submitted passwords, links and financial fields out of responses.
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.middleware("http")
async def private_api(request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    if request.method not in {"GET", "HEAD"} and request.headers.get("X-Suma") != "1":
        return JSONResponse({"detail": "Forbidden"}, status_code=403)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error("api_failure type=%s", type(exc).__name__)
        response = JSONResponse({"detail": "Request failed"}, status_code=500)
    response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(capture.router)
app.include_router(review.router)
app.include_router(dashboard.router)
app.include_router(export.router)


def check_database(db):
    db.execute(text("SELECT id FROM users LIMIT 1"))


@app.get("/api/health")
def health(db=Depends(get_db)):
    try:
        check_database(db)
        return {"ok": True}
    except Exception:
        logger.error("database_unavailable")
        return JSONResponse({"ok": False}, status_code=503)


# Serve the PWA if the frontend folder is present (single-droplet deployment)
frontend = Path(__file__).resolve().parents[2] / "frontend"
if frontend.exists():
    app.mount("/", StaticFiles(directory=str(frontend), html=True), name="frontend")
