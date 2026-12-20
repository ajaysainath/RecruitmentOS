from app.routers import voice_interviews
import logging
from contextlib import asynccontextmanager
from app.routers.jobs import router as jobs_router
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.database import Database
from pymongo.errors import PyMongoError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.routers.applications import router as applications_router
from app.core.config import settings
from app.db import ensure_indexes, get_db, ping
from app.routers import auth, candidates
from app.routers import email_templates
from app.routers import workflows
from app.routers import recruitment_decisions
from app.routers import interviews
from app.routers import hiring_decisions
from app.routers import campaigns, delivery_monitoring, dashboard

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = get_db()
    if ping(db):
        ensure_indexes(db)
    else:
        logger.warning("Starting without a database connection; check MONGODB_URI")
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.state.limiter = auth.limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(PyMongoError)
async def database_error_handler(_: Request, exc: PyMongoError) -> JSONResponse:
    logger.error("Database error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "The database is unavailable right now. Please try again shortly."},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(candidates.router)
app.include_router(jobs_router)
app.include_router(applications_router)
app.include_router(email_templates.router)
app.include_router(workflows.router)
app.include_router(recruitment_decisions.router)
app.include_router(interviews.router)
app.include_router(hiring_decisions.router)
app.include_router(campaigns.router)
app.include_router(delivery_monitoring.router)
app.include_router(dashboard.router)
app.include_router(voice_interviews.router)


@app.get("/api/health", tags=["system"])
def health(db: Database = Depends(get_db)) -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
        "database": "up" if ping(db) else "down",
    }
