"""Serve the Atlas console and its locally built static assets."""
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse

routes = APIRouter(include_in_schema=False)
DIST = Path(__file__).resolve().parents[1] / "dashboard" / "next"

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


@routes.get("/")
@routes.get("/dashboard/legacy/")
async def dashboard_redirect():
    return RedirectResponse("/dashboard/")


@routes.get("/dashboard/")
@routes.get("/dashboard/next/")
async def console():
    file = DIST / "index.html"
    if not file.is_file():
        return PlainTextResponse("Atlas web assets are missing. Build with npm ci --prefix frontend and npm run build --prefix frontend.", status_code=503, headers=HEADERS)
    return FileResponse(file, headers=HEADERS)


@routes.get("/dashboard/next/licenses/clawui.txt")
async def license_notice():
    file = DIST / "licenses" / "clawui.txt"
    if not file.is_file():
        raise HTTPException(404)
    return FileResponse(file, headers=HEADERS, media_type="text/plain")


@routes.get("/dashboard/next/assets/{name}")
async def asset(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.(js|css|svg|woff2?)", name):
        raise HTTPException(404)
    file = DIST / "assets" / name
    if not file.is_file():
        raise HTTPException(404)
    return FileResponse(file, headers={**HEADERS, "Cache-Control": "public, max-age=31536000, immutable"})
