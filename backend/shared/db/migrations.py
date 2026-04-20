"""Database migration helper using Alembic programmatically."""

import asyncio
from backend.shared.db.database import engine, Base


async def create_tables():
    """Create all tables. Used for development/testing."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Tables created successfully")


async def drop_tables():
    """Drop all tables. USE WITH CAUTION."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    print("Tables dropped")


if __name__ == "__main__":
    asyncio.run(create_tables())
