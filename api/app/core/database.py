from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings
import sys
import asyncio

# Usamos SelectorEventLoop debido a que python usa por defecto ProactorEventLoop y este no es compatible con windows
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

class Base(DeclarativeBase):
    pass

# Async
async_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_pre_ping=True
)
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

async def get_async_db():
    async with AsyncSessionLocal() as session:
        yield session

async def test_connection():
    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            print("Connection successful")
    except Exception as e:
        print("Connection failed. Error: ", e)

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(
            test_connection(),
            loop_factory=lambda: asyncio.SelectorEventLoop(),
        )
    else:
        asyncio.run(test_connection())
