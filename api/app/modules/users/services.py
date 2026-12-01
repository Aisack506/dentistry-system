from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.auth.repositories import AuthRepository
from app.core.exceptions import ServiceError
from app.modules.users.repositories import UserRepository
from app.modules.auth.models import User
import logging

logger = logging.getLogger(__name__)

class UserService:
    def __init__(self, db: AsyncSession, user_repo: UserRepository, auth_repo: AuthRepository):
        self.db = db
        self.user_repo = user_repo
        self.auth_repo = auth_repo

    async def deactivate_user(self, user_id: int, admin_id: int):
        try:
            user: User | None = await self.user_repo.get_user_by_id(user_id, only_active=True)
            if not user:
                raise ServiceError(status_code=404, detail="User not found")

            # Revocamos todos sus refresh_tokens
            await self.auth_repo.revoke_all_refresh_tokens(user_id)

            # desactivamos user
            # Le subimos la versión a su token_version para inhabilitar sessiones abiertas actualmente
            data_dict = {
                'is_active': False,
                'token_version': user.token_version + 1
            }
            await self.user_repo.update_user(user_id, data_dict)

            await self.db.commit()
            logger.info("User deactivated successfully user_id=%s admin_id=%s", user_id, admin_id)
            return True
        except ServiceError as e:
            await self.db.rollback()
            logger.warning("Failed while deactivating user user_id=%s admin_id=%s reason=%s", user_id, admin_id,
                           e.detail)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error deactivating user user_id=%s", user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def get_all_users(self, skip: int = 0, limit: int = 100):
        users = await self.user_repo.get_all_users(skip, limit)
        return users

    async def get_user_by_email(self, email: str, only_active: bool = False):
        return await self.user_repo.get_user_by_email(email, only_active)

    async def get_user_by_id(self, id_user: int, only_active: bool = False):
        return await self.user_repo.get_user_by_id(id_user, only_active)