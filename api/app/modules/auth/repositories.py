from sqlalchemy import select, update, insert, delete
from sqlalchemy.orm import joinedload
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User

from datetime import datetime, timezone, date
from .models import RefreshToken

class AuthRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register_user(self, data:dict):
        stmt = insert(User).values(**data).returning(User)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def get_refresh_token_by_id(self, refresh_token_id: int):
        stmt = select(RefreshToken).options(joinedload(RefreshToken.owner)).where(RefreshToken.id == refresh_token_id)
        result = await self.db.execute(stmt)
        return result.scalars().one_or_none()

    async def get_refresh_tokens(self, user_id:int=None, limit:int=None, offset:int=None, revoked:bool=None,
                                  date_from:date=None, date_to:date=None):
        stmt = select(RefreshToken)
        if user_id:
            stmt = stmt.where(RefreshToken.user_id == user_id)
        if revoked is not None:
            stmt = stmt.where(RefreshToken.revoked.is_(revoked))
        if date_from:
            stmt = stmt.where(RefreshToken.created_at >= date_from)
        if date_to:
            stmt = stmt.where(RefreshToken.created_at <= date_to)

        stmt = stmt.order_by(RefreshToken.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_refresh_token_by_jti(self, token_jti: str):
        stmt =(
            select(RefreshToken)
            .options(joinedload(RefreshToken.owner))
            .where(RefreshToken.token_jti == token_jti)
            .with_for_update(of=RefreshToken) # Bloquea solo la tabla de refresh tokens y no la del user (debido al joinedload)
        )
        result = await self.db.execute(stmt)
        return result.scalars().one_or_none()

    async def create_refresh_token(self, data: dict):
        stmt = insert(RefreshToken).values(**data)
        result = await self.db.execute(stmt)

        refresh_token_id = result.inserted_primary_key[0]

        return refresh_token_id

    async def update_refresh_token(self, refresh_token_id: int, data: dict):
        stmt = update(RefreshToken).where(RefreshToken.id == refresh_token_id).values(**data)
        await self.db.execute(stmt)

    async def revoke_all_refresh_tokens(self, user_id: int):
        stmt = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked==False).values(revoked=True)
        await self.db.execute(stmt)

    async def delete_expired_refresh_tokens(self):
        stmt = delete(RefreshToken).where(RefreshToken.expires_at < datetime.now(timezone.utc))
        await self.db.execute(stmt)

    async def revoke_token_family(self, compromised_jti: str):
        base_cte = select(RefreshToken.token_jti).where(RefreshToken.token_jti == compromised_jti).cte(name="token_tree", recursive=True)

        recursive_cte = base_cte.union_all(
            select(RefreshToken.token_jti).join(
                base_cte, RefreshToken.parent_jti == base_cte.c.token_jti
            )
        )

        subquery = select(recursive_cte.c.token_jti)

        stmt = (
            update(RefreshToken)
            .where(RefreshToken.token_jti.in_(subquery))
            .values(revoked=True)
        )

        await self.db.execute(stmt)

