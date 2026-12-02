"""Serve the staged React console and its locally built static assets."""
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.api.admin import HEADERS

routes = APIRouter(include_in_schema=False)
DIST = Path(__file__).resolve().parents[1] / "dashboard" / "next"


@routes.get("/dashboard/next/")
async def console():
    file = DIST / "index.html"
    if not file.is_file():
        raise HTTPException(503, "Build the Atlas frontend with npm ci and npm run build")
    return FileResponse(file, headers=HEADERS)


@routes.get("/dashboard/next/assets/{name}")
async def asset(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.(js|css|woff2?)", name):
        raise HTTPException(404)
    file = DIST / "assets" / name
    if not file.is_file():
        raise HTTPException(404)
    return FileResponse(file, headers={**HEADERS, "Cache-Control": "public, max-age=31536000, immutable"})
