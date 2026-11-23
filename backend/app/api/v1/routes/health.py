import asyncio
import logging
from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


async def check_database_connection() -> bool:
    """Check database reachability if DATABASE_URL is configured."""
    if not settings.DATABASE_URL:
        return False

    try:
        connect_args = {}
        if "asyncpg" in settings.DATABASE_URL:
            # Short timeout to avoid hanging the healthcheck endpoint
            connect_args["timeout"] = 3

        engine = create_async_engine(
            settings.DATABASE_URL,
            connect_args=connect_args,
            pool_pre_ping=True,
        )
        try:
            async with asyncio.timeout(3.0):
                async with engine.connect() as conn:
                    await conn.execute(text("SELECT 1"))
            return True
        finally:
            await engine.dispose()
    except Exception as exc:
        logger.warning("Database healthcheck connection failed: %s", exc)
        return False


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint testing service status and database connectivity."""
    db_connected = await check_database_connection()
    return HealthResponse(
        status="ok",
        version=settings.VERSION,
        database_connected=db_connected,
    )
