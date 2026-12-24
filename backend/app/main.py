"""
Application entry point.

Run locally with:
    uvicorn app.main:app --reload

Interactive API docs are then at http://localhost:8000/docs
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.exceptions import register_exception_handlers
from app.seed import seed_demo_data
from app.services import UserService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("taskflow")


def prepare_database() -> None:
    """Create tables, make sure an admin exists, and optionally load demo data."""
    settings = get_settings()
    init_db()
    with SessionLocal() as db:
        UserService(db).ensure_first_admin(
            settings.first_admin_name, settings.first_admin_email, settings.first_admin_password
        )
        if settings.seed_demo_data:
            seed_demo_data(db)
    logger.info("Database ready")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Code that runs once when the server starts (before any request)."""
    prepare_database()
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        description="Project and task management for internal teams, with admin and employee roles.",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Let the React frontend (a different address) call this API from the browser.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
