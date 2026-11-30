import redis.asyncio as aioredis
from app.core.config import settings

async_redis_pool = aioredis.ConnectionPool.from_url(
    settings.REDIS_URL,
    max_connections=50,
    decode_responses=False,
)

# Instancia única reutilizable en toda la app
redis_client = aioredis.Redis(connection_pool=async_redis_pool)


def get_redis_client() -> aioredis.Redis:
    return redis_client


async def close_redis() -> None:
    await redis_client.aclose()
    await async_redis_pool.aclose()