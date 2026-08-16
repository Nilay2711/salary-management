"""FastAPI application.

Wiring only: create the app, mount routers, expose a health check. Anything
with a rule in it belongs in services.py or queries.py.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import analytics, employees, meta

app = FastAPI(
    title="Salary Management",
    description="Salary management for HR, replacing spreadsheet workflows.",
    version="0.1.0",
)

# The React dev server runs on a different origin. Tightened to the deployed
# origin before release; the API carries no credentials and no auth layer,
# per the agreed single-persona scope.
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
