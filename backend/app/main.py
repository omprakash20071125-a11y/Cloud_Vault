
import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware

from app.database import SessionLocal
from app.s3_client import check_storage_connection

from app.activity.router import router as activity_router
from app.auth.router import router as auth_router
from app.files.router import router as files_router
from app.storage.router import router as storage_router
from app.folders.router import router as folders_router
from app.recycle_bin.router import router as recycle_bin_router
from app.search.router import router as search_router

from app.files.cleanup import run_cleanup_job


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CLEANUP_INTERVAL_SECONDS = 300


# --------------------------------------------------
# Background cleanup scheduler
# --------------------------------------------------

async def cleanup_scheduler():
    """
    Run expired-upload cleanup periodically.

    Database and S3 operations run in a worker thread
    so the FastAPI event loop remains responsive.
    """

    while True:
        try:
            result = await asyncio.to_thread(run_cleanup_job)

            logger.info(
                "Expired upload cleanup completed: %s",
                result,
            )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("Expired upload cleanup job failed")

        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)


# --------------------------------------------------
# Application lifespan
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_task = asyncio.create_task(cleanup_scheduler())

    logger.info("Cloud Vault API started")
    logger.info("Expired upload cleanup scheduler started")

    try:
        yield

    finally:
        cleanup_task.cancel()

        with suppress(asyncio.CancelledError):
            await cleanup_task

        logger.info("Cloud Vault API shutting down")


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="Cloud Vault API",
    description=(
        "A self-hosted file storage platform with authentication, "
        "file management, folders, search, and storage quotas."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5501",
        "http://127.0.0.1:5501",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# Root endpoint
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to the Cloud Vault API!"
    }


# --------------------------------------------------
# Health checks
# --------------------------------------------------

@app.get("/health/live")
def liveness_check():
    """
    Confirms that the API process is alive.

    Does not check external dependencies.
    """

    return {
        "status": "alive"
    }


def check_database_connection():
    """
    Check PostgreSQL connectivity.

    The session is created, used, and closed
    within the same worker thread.
    """

    db = SessionLocal()

    try:
        db.execute(text("SELECT 1"))

    finally:
        db.close()


@app.get("/health/ready")
async def readiness_check():
    """
    Confirms that all required dependencies
    are reachable before accepting traffic.
    """

    try:
        # Check PostgreSQL in a worker thread.
        await asyncio.to_thread(check_database_connection)

    except Exception:
        logger.exception("Database readiness check failed")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable",
        )

    try:
        # Check S3-compatible object storage in a worker thread.
        storage_ready = await asyncio.to_thread(
            check_storage_connection
        )

        if not storage_ready:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Object storage is unavailable",
            )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Object storage readiness check failed")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Object storage is unavailable",
        )

    return {
        "status": "ready",
        "database": "connected",
        "object_storage": "connected",
    }


# --------------------------------------------------
# API routers
# --------------------------------------------------

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(files_router, prefix=API_PREFIX)
app.include_router(storage_router, prefix=API_PREFIX)
app.include_router(folders_router, prefix=API_PREFIX)
app.include_router(recycle_bin_router, prefix=API_PREFIX)
app.include_router(search_router, prefix=API_PREFIX)
app.include_router(activity_router, prefix=API_PREFIX)
