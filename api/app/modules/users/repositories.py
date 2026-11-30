from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.modules.auth.models import User

class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_user_by_email(self, email: str, only_active:bool=False) -> User:
        stmt = select(User).where(User.email == email)
        if only_active:
            stmt = stmt.where(User.is_active == True)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_user_by_id(self, user_id: int, only_active:bool=False) -> User:
        stmt = select(User).where(User.id == user_id)
        if only_active:
            stmt = stmt.where(User.is_active == True)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def update_user(self, user_id: int, data: dict):
        stmt = update(User).where(User.id == user_id).values(**data)
        await self.db.execute(stmt)

        return await self.get_user_by_id(user_id)

    async def get_all_users(self, offset: int, limit: int, only_active:bool=False):
        stmt = select(User).offset(offset).limit(limit)
        if only_active:
            stmt = stmt.where(User.is_active == True)

        result = await self.db.execute(stmt)
        return result.scalars().all()
