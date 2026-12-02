import hashlib
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Request
from .models import RefreshToken
from app.core.exceptions import ServiceError
from app.core.redis_client import get_redis_client
from app.modules.auth.models import User
from app.modules.users.repositories import UserRepository
from app.modules.auth.repositories import AuthRepository
from passlib.exc import UnknownHashError
from passlib.context import CryptContext
import jwt
import uuid
from datetime import datetime, timedelta, timezone, date
from app.core.config import settings
from user_agents import parse
import secrets
import logging

from .schemas import Register
from app.modules.patients.schemas import PatientCreate
from app.modules.patients.services import PatientService
from app.shared.enums import UserRole
from ..billing.services import BillingService

logger = logging.getLogger(__name__)

crypto = CryptContext(schemes=["argon2", "pbkdf2_sha256"], deprecated="auto")


class AuthService:

    def __init__(self, db: AsyncSession, auth_repo: AuthRepository, user_repo: UserRepository, patient_service: PatientService, billing_service: BillingService):
        self.db = db
        self.auth_repo = auth_repo
        self.user_repo = user_repo
        self.patient_service = patient_service
        self.billing_service = billing_service

    async def register(self, data: Register, request: Request):
        try:
            email_collision: int | None = await self.user_repo.get_user_id_by_email(data.email)
            if email_collision is not None:
                raise ServiceError(status_code=409, detail="User already exists")

            document_id_collision: int | None = await self.user_repo.get_user_id_by_document_id(data.document_id)
            if document_id_collision is not None:
                raise ServiceError(status_code=409, detail="User already exists")

            data_user = {
                "full_name": data.full_name,
                "email": data.email,
                "phone": data.phone,
                "document_id": data.document_id,
                "password_hash": self.generate_hash(data.password),
                "role": UserRole.PATIENT,
            }
            user = await self.auth_repo.register_user(data_user)
            await self.db.flush()

            # Create patient
            patient_payload = PatientCreate(
                user_id=user.id,
                birth_date=getattr(data, "birth_date", None),
            )
            patient = await self.patient_service.create_patient_profile(
                payload=patient_payload,
                commit=False,
            )
            # Create PatientAccount
            await self.billing_service.initialize_account_for_patient(patient_id=patient.id)

            # Get device info
            ip_address = request.headers.get("x-forwarded-for") or request.client.host if request.client else "unknown"
            ua_string = request.headers.get("user-agent", "")
            user_agent = parse(ua_string)
            device_info = {
                "ip_address": ip_address,
                "browser": f"{user_agent.browser.family} {user_agent.browser.version_string}",
                "os": f"{user_agent.os.family} {user_agent.os.version_string}",
                "device": user_agent.device.family
            }

            # Create refresh token
            cookie_fingerprint = secrets.token_urlsafe(32)
            fgp_hash = hashlib.sha256(cookie_fingerprint.encode()).hexdigest()
            refresh_token_data = {
                "user_id": user.id,
                "fingerprint_hash": fgp_hash,
                **device_info
            }
            refresh_token, jti = self.create_refresh_token(refresh_token_data)
            await self.auth_repo.create_refresh_token({**refresh_token_data, "token_jti": jti})

            # Create access token
            access_token_data = {
                "sub": f"{user.id}",
                "token_version": user.token_version,
            }
            access_token = self.create_access_token(access_token_data)

            logger.info("Registered successfully user=%s", user.id)
            await self.db.commit()

            return access_token, refresh_token, cookie_fingerprint
        except ServiceError as e:
            await self.db.rollback()
            logger.exception("Failed to register email=%s reason=%s", data.email, e.detail)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error registering user email=%s", data.email)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def login(self, username: str, password: str, request:Request) -> tuple:
        try:
            # Get user by email
            user: User | None = await self.user_repo.get_user_by_email(username, only_active=True)
            if not user:
                raise ServiceError(status_code=401, detail="Incorrect email or password")
            try:
                if not self.check_password(password, user.password_hash):
                    logger.warning("Login failed email=%s reason=bad_password", username)
                    raise ServiceError(status_code=401, detail="Incorrect email or password")
            except UnknownHashError:
                logger.warning("Stored password hash invalid email=%s", username)
                raise ServiceError(status_code=401, detail="Incorrect email or password")

            # Get device info
            ip_address = request.headers.get("x-forwarded-for") or request.client.host if request.client else "unknown"
            ua_string = request.headers.get("user-agent", "")
            user_agent = parse(ua_string)
            device_info = {
                "ip_address": ip_address,
                "browser": f"{user_agent.browser.family} {user_agent.browser.version_string}",
                "os": f"{user_agent.os.family} {user_agent.os.version_string}",
                "device": user_agent.device.family
            }

            # Create refresh token
            cookie_fingerprint = secrets.token_urlsafe(32)
            fgp_hash = hashlib.sha256(cookie_fingerprint.encode()).hexdigest()
            refresh_token_data = {
                "user_id": user.id,
                "fingerprint_hash": fgp_hash,
                **device_info
            }
            refresh_token, jti = self.create_refresh_token(refresh_token_data)
            await self.auth_repo.create_refresh_token({**refresh_token_data, "token_jti":jti})

            # Create access token
            access_token_data = {
                "sub": f"{user.id}",
                "token_version": user.token_version,
            }
            access_token = self.create_access_token(access_token_data)

            await self.db.commit()
            logger.info("Login successful user=%s", user.id)

            return access_token, refresh_token, cookie_fingerprint
        except ServiceError as e:
            await self.db.rollback()
            print("Error: ",e.detail)
            logger.exception("Failed to login email=%s reason=%s", username, e.detail)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error authenticating user email=%s", username)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def get_refresh_token(self, refresh_token: str):
        try:
            try:
                payload = jwt.decode(refresh_token, settings.SECRET_KEY, issuer=settings.ISSUER, algorithms=settings.ALGORITHM)
                token_jti: str = payload.get("jti")
                user_refresh_token: RefreshToken | None = await self.auth_repo.get_refresh_token_by_jti(token_jti)
            except jwt.ExpiredSignatureError:
                raise ServiceError(401, "Refresh token expired")
            except jwt.PyJWTError:
                raise ServiceError(401, "Invalid refresh token")
            except (AttributeError, ValueError):
                raise ServiceError(status_code=401, detail="Unauthorized")

            if not user_refresh_token:
                raise ServiceError(status_code=401, detail="Unauthorized")

            if user_refresh_token.expires_at < datetime.now(timezone.utc):
                raise ServiceError(status_code=401, detail="Unauthorized")

            if not user_refresh_token.owner.is_active:
                raise ServiceError(status_code=401, detail="Unauthorized")

            return user_refresh_token

        except UnknownHashError:
            raise ServiceError(status_code=401, detail="Unauthorized")
        except ServiceError as e:
            logger.warning("Failed to get refresh token refresh_token=%s error=%s",refresh_token, e.detail)
            raise
        except Exception:
            logger.exception("Unexpected error getting refresh token")
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def refresh_token_pair(self, refresh_token: str, request:Request):
        try:
            user_refresh_token: RefreshToken = await self.get_refresh_token(refresh_token)

            client_cookie_fgp = request.cookies.get("secure_fgp")
            if not client_cookie_fgp:
                await self.auth_repo.update_refresh_token(user_refresh_token.id, {"revoked": True})
                await self.db.commit()
                raise ServiceError(403, "Missing security context")

            client_fgp_hash = hashlib.sha256(client_cookie_fgp.encode()).hexdigest()
            if user_refresh_token.fingerprint_hash != client_fgp_hash:
                # Los hashes no coinciden. El atacante clonó el User-Agent pero inventó la cookie
                await self.auth_repo.revoke_token_family(compromised_jti=user_refresh_token.token_jti)
                await self.db.commit()
                raise ServiceError(403, "Security footprint mismatch. Session terminated.")

            # verify if this refresh token is not revoked otherwise all device sessions will be revoked
            if user_refresh_token.revoked:
                await self.auth_repo.revoke_token_family(compromised_jti=user_refresh_token.token_jti)
                await self.db.commit()

                logger.critical("refresh token reuse was detected. The token family have been revoked from this device jti=%s",
                    user_refresh_token.token_jti
                )
                raise ServiceError(403, "Compromised session. Please login again.")

            # Get and verify that the current device is the same as the one associated with the refresh token
            user_agent = parse(request.headers.get("user-agent", ""))
            current_os = f"{user_agent.os.family} {user_agent.os.version_string}"
            current_browser = f"{user_agent.browser.family} {user_agent.browser.version_string}"
            if user_refresh_token.os != current_os or user_refresh_token.browser != current_browser:
                await self.auth_repo.update_refresh_token(user_refresh_token.id, {"revoked": True})
                await self.db.commit()
                raise ServiceError(403, "Inconsistent device context")


            # Creamos el nuevo token
            token_data = {
                "sub": str(user_refresh_token.user_id),
                "token_version": user_refresh_token.owner.token_version,
            }
            access_token = self.create_access_token(data=token_data)


            # Rotamos el refresh token (Creamos uno nuevo y revocamos el actual)
            await self.auth_repo.update_refresh_token(user_refresh_token.id, {"revoked": True})
            cookie_fingerprint = secrets.token_urlsafe(32)
            fgp_hash = hashlib.sha256(cookie_fingerprint.encode()).hexdigest()
            refresh_token_data = {
                "user_id": user_refresh_token.user_id,
                "parent_jti":user_refresh_token.token_jti,
                "fingerprint_hash": fgp_hash,
                "ip_address": user_refresh_token.ip_address,
                "browser": user_refresh_token.browser,
                "os": user_refresh_token.os,
                "device": user_refresh_token.device,
            }
            refresh_token, token_jti = self.create_refresh_token(refresh_token_data)
            await self.auth_repo.create_refresh_token({**refresh_token_data, "token_jti": token_jti})

            # Agregamos el actual access token a la blacklist
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                current_access_token = auth_header[7:]
                await self.blacklist_access_token(current_access_token)
            else:
                logger.warning("Logout requested without a valid Bearer Authorization header for user_id=%s"
                               , user_refresh_token.user_id)

            # Devolvemos el nuevo access token y el refresh_token rotado
            await self.db.commit()
            logger.info("Refresh token rotated and access token created successfully user_id=%s",
                        user_refresh_token.user_id)

            return access_token, refresh_token, cookie_fingerprint

        except ServiceError as e:
            await self.db.rollback()
            logger.warning("Failed to refresh access token refresh_token_id=%s error=%s",
                           self._extract_refresh_token_id(refresh_token), e.detail)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error refreshing token")
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def revoke_refresh_token(self, refresh_token: str, user_id: int, request: Request):
        try:
            user_refresh_token: RefreshToken = await self.get_refresh_token(refresh_token)

            if user_refresh_token.user_id != user_id:
                raise ServiceError(status_code=403, detail="Refresh token error")

            if not user_refresh_token.revoked:
                data_dict = {"revoked": True}
                await self.auth_repo.update_refresh_token(user_refresh_token.id, data_dict)

            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                current_access_token = auth_header[7:]
                await self.blacklist_access_token(current_access_token)
            else:
                logger.warning("Logout requested without a valid Bearer Authorization header for user_id=%s", user_id)

            await self.db.commit()
            logger.info("Refresh token revoked successfully user_id=%s", user_id)
            return True

        except ServiceError as e:
            await self.db.rollback()
            logger.warning("Error revoking refresh token user_id=%s reason=%s", user_id, e.detail)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error revoking refresh token user_id=%s", user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def revoke_refresh_token_by_id(self, session_id: int, user:User):
        user_id = user.id
        user_rol = user.role
        try:
            refresh_token: RefreshToken | None = await self.auth_repo.get_refresh_token_by_id(session_id)
            if not refresh_token or refresh_token.revoked or user_rol != UserRole.ADMIN and refresh_token.user_id != user_id:
                raise ServiceError(status_code=404, detail="Session not found")

            if refresh_token.expires_at < datetime.now(timezone.utc):
                raise ServiceError(status_code=403, detail="Session expired")

            await self.auth_repo.update_refresh_token(session_id, {"revoked": True})

            await self.db.commit()
            if user_rol == UserRole.ADMIN:
                logger.info("Session logged out successfully session_id=%s admin_id=%s", session_id, user_id)
            else:
                logger.info("Session logged out successfully session_id=%s user_id=%s", session_id, user_id)

        except ServiceError as e:
            await self.db.rollback()
            if user_rol == UserRole.ADMIN:
                logger.exception("Failed to logout session session_id=%s admin_id=%s reason=%s", session_id, user_id,
                                 e.detail)
            else:
                logger.exception("Failed to logout session session_id=%s user_id=%s reason=%s", session_id, user_id,
                                 e.detail)
            raise
        except Exception:
            await self.db.rollback()
            if user_rol == UserRole.ADMIN:
                logger.exception("Unexpected error while closing session session_id=%s admin_id=%s", session_id,
                                 user_id)
            else:
                logger.exception("Unexpected error while closing session session_id=%s user_id=%s", session_id, user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def revoke_all_refresh_token(self, current_user: User):
        current_user_id = current_user.id
        try:
            # Revocamos todos los refresh tokens
            await self.auth_repo.revoke_all_refresh_tokens(current_user_id)

            # Actualizamos token_version del user
            data_dict = {
                "token_version": current_user.token_version + 1,
            }
            await self.user_repo.update_user(current_user_id, data_dict)

            await self.db.commit()
            logger.info("Refresh Tokens revoked successfully user_id=%s", current_user_id)
            return True
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error revoking refresh tokens user_id=%s", current_user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def clean_up_expired_tokens(self):
        try:
            await self.auth_repo.delete_expired_refresh_tokens()

            await self.db.commit()
            logger.info("Refresh tokens cleaned up successfully")
            return True
        except Exception:
            await self.db.rollback()
            logger.exception("Error while cleaning up expired refresh tokens")
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def read_my_refresh_tokens(self, user_id: int):
        try:
            refresh_tokens = await self.auth_repo.get_refresh_tokens(user_id, revoked=False)
            logger.info("Refresh tokens read successfully  user_id=%s", user_id)
            return refresh_tokens
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error getting refresh tokens")
            raise ServiceError(status_code=500, detail="Database transaction failed")

    async def read_refresh_tokens(self, user: User, user_id:int=None, limit:int=None, offset:int=None, revoked:bool=None,
                                  date_from:date=None, date_to:date=None):
        try:
            refresh_tokens = await self.auth_repo.get_refresh_tokens(user_id, limit, offset, revoked, date_from, date_to)
            logger.info("Refresh tokens read successfully  admin_id=%s", user.id)
            return refresh_tokens
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error getting refresh token")
            raise ServiceError(status_code=500, detail="Database transaction failed")

    @staticmethod
    async def blacklist_access_token(access_token:str):
        try:
            payload = jwt.decode(access_token, settings.SECRET_KEY, issuer=settings.ISSUER ,algorithms=[settings.ALGORITHM])

            expires_at_timestamp = payload.get("exp")

            current_time_timestamp = datetime.now(timezone.utc).timestamp()

            expires_in_seconds = int(expires_at_timestamp - current_time_timestamp)

            if expires_in_seconds <= 0:
                return True

            redis_client =  get_redis_client()
            await redis_client.set(
                name=f"blacklist:{access_token}",
                ex=expires_in_seconds,
                value="true"
            )

            logger.info("Access token was added within black list with time of %s seconds", expires_in_seconds)
            return True
        except jwt.PyJWTError:
            raise ServiceError(status_code=401, detail="Invalid token")

    @staticmethod
    def generate_hash(password):
        return crypto.hash(password)

    @staticmethod
    def check_password(password, password_hash):
        return crypto.verify(password, password_hash)

    @staticmethod
    def create_access_token(data: dict):
        payload = data.copy()

        payload.update({
            "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            "iat": datetime.now(timezone.utc),
            "iss": settings.ISSUER
        })

        access_token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        return access_token

    @staticmethod
    def create_refresh_token(data: dict):
        token_jti = str(uuid.uuid4())
        iat = datetime.now(timezone.utc)
        exp = iat + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        payload = {
            "sub": str(data.get("user_id")),
            "scope": data.get("user_scopes"),
            "iat": iat,
            "exp": exp,
            "jti": token_jti,
            "iss": settings.ISSUER,
            "fgp": data.get("fingerprint_hash"),
        }

        data.update({"expires_at": exp, "created_at": iat})

        raw_refresh_token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

        return raw_refresh_token, token_jti

    @staticmethod
    def _extract_refresh_token_id(refresh_token: str):
        try:
            return int(refresh_token.split(".", 1)[0])
        except (ValueError, TypeError):
            return None

