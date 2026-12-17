"""Private, single-process signup preview. Run from backend in its own process."""

import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, FileResponse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FRONTEND = ROOT / "frontend"
sys.path.insert(0, str(ROOT / "backend"))
if "app.config" in sys.modules or Path.cwd() != ROOT / "backend":
    raise RuntimeError("Start the preview separately from backend")

# The demo never connects to configured books, mail or paid extraction.
sandbox = TemporaryDirectory(dir=ROOT.parent, prefix="suma-preview-")
addresses = {
    secrets.token_hex(12): f"guest-{secrets.token_hex(4)}@example.org"
    for _ in range(256)
}
os.environ.update(
    DATABASE_URL=f"sqlite:///{sandbox.name}/demo.db",
    UPLOAD_DIR=f"{sandbox.name}/uploads",
    BETA_EMAILS=",".join(addresses.values()),
    SMTP_HOST="",
    PRODUCTION="false",
    ANTHROPIC_API_KEY="",
    EXTRACTION_DAILY_LIMIT="0",
)
from app.database import engine, require_current_schema
from app.main import app as suma
from app.routers import auth

command.upgrade(Config("alembic.ini"), "head")
require_current_schema(engine)
app = FastAPI(openapi_url=None)
cookie = "__Host-suma-preview"
mail = {}
available = list(addresses)


def deliver(email, token, locale):
    # The app still generates, hashes, expires and consumes the invitation.
    # Only the delivery transport is local to this process.
    mail[email] = (monotonic() + 900, token, locale)


auth.send_link = deliver


@app.middleware("http")
async def isolate(request: Request, call_next):
    if (
        request.url.path.startswith("/api/demo/")
        and request.headers.get("X-Suma") != "1"
    ):
        return Response(status_code=403)
    if request.method == "POST" and request.url.path == "/api/auth/link":
        try:
            payload = await request.json()
        except ValueError:
            return Response(status_code=400)
        owner = addresses.get(request.cookies.get(cookie))
        if not owner or not isinstance(payload, dict) or payload.get("email") != owner:
            return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/demo/address")
async def address(request: Request, response: Response, fresh: bool = False):
    key = request.cookies.get(cookie)
    if fresh or key not in addresses or key in available:
        if not available:
            raise HTTPException(429)
        key = available.pop()
        response.set_cookie(cookie, key, secure=True, httponly=True, samesite="strict")
    return {"email": addresses[key]}


@app.post("/api/demo/message")
async def message(request: Request):
    email = addresses.get(request.cookies.get(cookie))
    item = mail.pop(email, None)
    if not item or item[0] <= monotonic():
        raise HTTPException(404)
    return {"access": item[1], "lang": item[2]}


@app.get("/locales/{locale}.json")
def copy(locale: str):
    if locale not in ("en", "es"):
        raise HTTPException(404)
    path = f"locales/{locale}.json"
    return json.loads((FRONTEND / path).read_text()) | json.loads(
        (HERE / path).read_text()
    )


@app.get("/demo-app.js")
def application_js():
    # Avoid cached translations from an earlier preview on first load.
    source = (FRONTEND / "app.js").read_text()
    return Response(
        source.replace("locales/${requested}.json", "locales/${requested}.json?signup"),
        media_type="application/javascript",
    )


@app.get("/demo.js")
def js():
    return FileResponse(HERE / "demo.js")


@app.get("/demo.css")
def css():
    return FileResponse(HERE / "demo.css")


@app.get("/sw.js")
def worker():
    # Retire the previous sample-books shell on this preview origin only.
    return Response(
        """
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const key of await caches.keys()) if (key.startsWith("suma-")) await caches.delete(key);
  await self.clients.claim();
})()));
""",
        media_type="application/javascript",
    )


@app.get("/")
@app.get("/signup")
def index():
    html = (FRONTEND / "index.html").read_text()
    html = html.replace("</head>", '<link rel="stylesheet" href="/demo.css"></head>')
    html = html.replace("</header>", "</header>" + (HERE / "banner.html").read_text())
    html = html.replace(
        '<form id="signIn">', (HERE / "signup.html").read_text() + '<form id="signIn">'
    )
    html = html.replace('src="app.js"', 'src="/demo-app.js"')
    return HTMLResponse(
        html.replace("</body>", '<script src="/demo.js"></script></body>')
    )


app.mount("/", suma)
