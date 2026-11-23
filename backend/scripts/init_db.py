import asyncio
import logging
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text
from app.core.database import Base, engine
# Import all models so they are registered on Base.metadata
from app.models import (
    AnalyticsMetric,
    FeedbackItem,
    PRD,
    Theme,
    ThemeEvidence,
    Workspace,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("init_db")


async def init_database():
    logger.info("Initializing Veritas PostgreSQL database...")
    async with engine.begin() as conn:
        logger.info("Enabling pgvector extension...")
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

        logger.info("Creating all tables registered on Base.metadata...")
        await conn.run_sync(Base.metadata.create_all)

    await engine.dispose()
    logger.info("Database tables and indexes created successfully!")


if __name__ == "__main__":
    asyncio.run(init_database())
