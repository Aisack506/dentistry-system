import redis.asyncio as aioredis
from fastapi import HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer
from starlette import status
from app.modules.auth.models import User
from sqlalchemy.ext.asyncio import AsyncSession
from .database import get_async_db
from typing import Annotated
from app.core.config import settings
from app.modules.users.services import UserService
from app.modules.auth.services import AuthService
from app.modules.users.repositories import UserRepository
from app.modules.auth.repositories import AuthRepository
import jwt
from jwt.exceptions import InvalidTokenError
from .redis_client import get_redis_client
from app.modules.catalog.repositories import CatalogRepository
from app.modules.catalog.services import CatalogService
from app.modules.clinical.repositories import ClinicalRepository
from app.modules.clinical.services import ClinicalService
from app.modules.doctors.repositories import DoctorRepository
from app.modules.doctors.services import DoctorService
from app.modules.patients.repositories import PatientRepository
from app.modules.patients.services import PatientService
from app.shared.enums import UserRole
from ..modules.appointments.repositories import AppointmentRepository
from ..modules.appointments.services import AppointmentService
from ..modules.billing.repositories import BillingRepository
from ..modules.billing.services import BillingService
from ..modules.clinical.schemas import ClinicalActor

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

def get_user_services(db: Annotated[AsyncSession, Depends(get_async_db)]) -> UserService:
    user_repo = UserRepository(db)
    auth_repo = AuthRepository(db)
    return UserService(db=db, user_repo=user_repo, auth_repo=auth_repo)

def get_auth_services(db: Annotated[AsyncSession, Depends(get_async_db)]) -> AuthService:
    user_repo = UserRepository(db)
    auth_repo = AuthRepository(db)
    patient_repo = PatientRepository(db)
    patient_service =  PatientService(db=db, patient_repo=patient_repo)
    billing_repo = BillingRepository(db)
    billing_service = BillingService(db=db, billing_repo=billing_repo)
    auth_services = AuthService(db=db, user_repo=user_repo, auth_repo=auth_repo, patient_service=patient_service, billing_service=billing_service)
    return auth_services

def get_patient_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> PatientService:
    patient_repo = PatientRepository(db)
    return PatientService(db=db, patient_repo=patient_repo)

def get_doctor_service(
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> DoctorService:
    doctor_repo = DoctorRepository(db)
    user_repo = UserRepository(db)
    return DoctorService(db=db, doctor_repo=doctor_repo, user_repo=user_repo)

def get_catalog_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> CatalogService:
    catalog_repo = CatalogRepository(db)
    return CatalogService(db=db, catalog_repo=catalog_repo)

def get_clinical_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> ClinicalService:
    clinical_repo = ClinicalRepository(db)
    return ClinicalService(db=db, clinical_repo=clinical_repo)

def get_billing_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> BillingService:
    billing_repo = BillingRepository(db)
    return BillingService(db=db, billing_repo=billing_repo)

def get_appointment_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> AppointmentService:
    appointment_repo = AppointmentRepository(db)
    doctor_service = DoctorService(db=db, doctor_repo=DoctorRepository(db))
    billing_service = BillingService(db=db, billing_repo=BillingRepository(db))
    return AppointmentService(
        db=db,
        appointment_repo=appointment_repo,
        doctor_service=doctor_service,
        billing_service=billing_service,
    )

async def get_current_user(
        service: Annotated[UserService, Depends(get_user_services)],
        token: Annotated[str, Depends(oauth2_scheme)],
        redis_client: Annotated[aioredis.Redis, Depends(get_redis_client)],
) -> User:

    # Validar que el access token no esté en la blacklist
    if await redis_client.exists(f"blacklist:{token}"):
        raise HTTPException(
            status_code=401,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"}
        )

    try:
        data = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.ISSUER
        )
        username = int(data.get("sub"))

        token_version = int(data.get("token_version"))

    except (InvalidTokenError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user: User | None = await service.get_user_by_id(username)

    # Validamos que el user exista
    if not user:
        raise HTTPException(
            status_code=401,
            detail="User no longer exists",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Validamos la versión del token actual con la de la DB
    if token_version != user.token_version:
        raise HTTPException(
            status_code=401,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return user


def get_current_active_user(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    if not current_user.is_active:
        raise HTTPException(status_code=403,
                            detail="Inactive user",
                            headers={"WWW-Authenticate": "Bearer"})

    return current_user

def get_current_patient(current_user: Annotated[User, Depends(get_current_active_user)]) -> User:
    if current_user.role != UserRole.PATIENT:
        raise HTTPException(status_code=403,
                            detail="Not enough permissions",
                            headers={"WWW-Authenticate": "Bearer"})
    return current_user

def get_current_doctor(current_user: Annotated[User, Depends(get_current_active_user)]) -> User:
    if current_user.role != UserRole.DOCTOR:
        raise HTTPException(status_code=403,
                            detail="Not enough permissions",
                            headers={"WWW-Authenticate": "Bearer"})
    return current_user


def get_current_admin_user(current_user: Annotated[User, Depends(get_current_active_user)]) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403,
                            detail="Not enough permissions - needed permission: admin",
                            headers={"WWW-Authenticate": "Bearer"})
    return current_user

async def get_clinical_actor(
    current_user: Annotated[User, Depends(get_current_active_user)],
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
) -> ClinicalActor:
    if current_user.role == UserRole.ADMIN:
        return ClinicalActor(user=current_user, doctor_id=None)

    if current_user.role == UserRole.DOCTOR:
        if clinical_service.doctor_repo is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Doctor repository is not configured",
            )
        doctor = await clinical_service.doctor_repo.get_by_user_id(current_user.id)
        if doctor is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor profile not found for current user",
            )
        return ClinicalActor(user=current_user, doctor_id=doctor.id)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only doctors or administrators can access clinical records",
    )

def require_roles(*allowed_roles: UserRole):
    async def role_checker(
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="Not enough permissions",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return current_user

    return role_checker