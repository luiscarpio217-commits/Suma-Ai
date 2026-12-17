"""Suma API — plain-language money tracking for self-employed households.
Run:  uvicorn app.main:app --reload  (from backend/)"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from .database import require_current_schema, engine
from .routers import auth, capture, dashboard, export, review, transactions


app = FastAPI(title="Suma", version="0.1.0")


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
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(capture.router)
app.include_router(review.router)
app.include_router(dashboard.router)
app.include_router(export.router)


@app.on_event("startup")
def startup():
    require_current_schema(engine)


@app.get("/api/health")
def health():
    return {"ok": True}


# Serve the PWA if the frontend folder is present (single-droplet deployment)
frontend = Path(__file__).resolve().parents[2] / "frontend"
if frontend.exists():
    app.mount("/", StaticFiles(directory=str(frontend), html=True), name="frontend")
