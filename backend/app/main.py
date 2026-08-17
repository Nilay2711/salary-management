"""FastAPI application.

Wiring only: create the app, mount routers, serve the built frontend, expose a
health check. Anything with a rule in it belongs in services.py or queries.py.
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routers import analytics, employees, meta

app = FastAPI(
    title="Salary Management",
    description="Salary management for HR, replacing spreadsheet workflows.",
    version="0.1.0",
)

# Only needed in development, where Vite serves the UI on its own port. In
# production the app below serves the built assets from this same origin, so no
# cross-origin request is ever made. The API carries no credentials and no auth
# layer, per the agreed single-persona scope.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(employees.router)
app.include_router(analytics.router)
app.include_router(meta.router)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    """Liveness probe for the deployment platform."""
    return {"status": "ok"}


# Serve the built React app from the same origin as the API. Mounted last, so
# the routes above take precedence; html=True makes StaticFiles fall back to
# index.html for directory requests.
#
# Guarded on existence because the directory does not exist during development
# or in the test suite, and an unguarded mount would fail at import time.
_DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
STATIC_DIR = Path(os.getenv("STATIC_DIR", _DEFAULT_STATIC_DIR))

if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")
