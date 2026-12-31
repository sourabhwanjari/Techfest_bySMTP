"""
FastAPI entry point for the Tech Fest Event Registration API.

Run locally:
    uvicorn app.main:app --reload --port 8000

Run in production (Render) with a SINGLE worker so locks, sessions, and
confirmation tokens stay consistent:
    uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.limiter import limiter
from app.routes import admin, payments, public
from app.sheets_service import sheets_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to Google Sheets on startup and safely ensure tabs/headers exist."""
    try:
        sheets_service.connect()
    except Exception as exc:
        logger.warning("Startup Google Sheets connection skipped: %s", exc)
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Attach slowapi rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(Exception)
async def safe_global_exception_handler(request: Request, exc: Exception):
    """Never leak stack traces or internal errors to end users."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )


# Allow ONLY configured frontend origins (no wildcard) with credential cookies
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

# Register routes
app.include_router(public.router)
app.include_router(payments.router)
app.include_router(admin.router)
