import logging
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ServiceError
from app.modules.patients.models import Patient
from app.modules.patients.repositories import PatientRepository
from app.modules.patients.schemas import PatientCreate, PatientUpdate

logger = logging.getLogger(__name__)


class PatientService:
    def __init__(self, db: AsyncSession, patient_repo: PatientRepository):
        self.db = db
        self.patient_repo = patient_repo

    async def create_patient_profile(
        self,
        payload: PatientCreate,
        *,
        commit: bool = True,
    ) -> Patient:
        try:
            patient = await self.patient_repo.create(
                {
                    "user_id": payload.user_id,
                    "birth_date": payload.birth_date,
                }
            )

            if commit:
                await self.db.commit()
                await self.db.refresh(patient)

            logger.info(
                "Patient profile created user_id=%s patient_id=%s",
                payload.user_id,
                patient.id,
            )
            return patient
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating patient profile user_id=%s: %s", payload.user_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Patient profile already exists or user does not exist",
            ) from exc
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating patient profile user_id=%s", payload.user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def get_patient(self, patient_id: int) -> Patient:
        patient = await self.patient_repo.get_by_id(patient_id, include_user=True)
        if not patient:
            raise ServiceError(status_code=404, detail="Patient not found")
        return patient

    async def get_patient_by_user_id(self, user_id: int) -> Patient:
        patient = await self.patient_repo.get_by_user_id(user_id, include_user=True)
        if not patient:
            raise ServiceError(status_code=404, detail="Patient profile not found")
        return patient

    async def list_patients(self, skip: int = 0, limit: int = 100) -> list[Patient]:
        return await self.patient_repo.list_all(offset=skip, limit=limit, include_user=True)

    async def update_patient(self, patient_id: int, payload: PatientUpdate) -> Patient:
        update_data = payload.model_dump(exclude_unset=True)

        try:
            if not update_data:
                patient = await self.patient_repo.get_by_id(patient_id, include_user=True)
                if not patient:
                    raise ServiceError(status_code=404, detail="Patient not found")
                return patient

            updated = await self.patient_repo.update(patient_id, update_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Patient not found")

            await self.db.commit()
            await self.db.refresh(updated)

            logger.info("Patient updated patient_id=%s", patient_id)
            return updated
        except ServiceError:
            await self.db.rollback()
            raise
        except Exception as exc:
            await self.db.rollback()
            logger.exception("Unexpected error updating patient patient_id=%s", patient_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_patient_by_user_id(self, user_id: int, payload: PatientUpdate) -> Patient:
        update_data = payload.model_dump(exclude_unset=True)

        try:
            if not update_data:
                patient = await self.patient_repo.get_by_user_id(user_id, include_user=True)
                if not patient:
                    raise ServiceError(status_code=404, detail="Patient profile not found")
                return patient

            updated = await self.patient_repo.update_by_user_id(user_id, update_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Patient profile not found")

            await self.db.commit()
            await self.db.refresh(updated)

            logger.info("Patient updated user_id=%s", user_id)
            return updated
        except ServiceError:
            await self.db.rollback()
            raise
        except Exception as exc:
            await self.db.rollback()
            logger.exception("Unexpected error updating patient user_id=%s", user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def record_appointment_outcome(
        self,
        patient_id: int,
        attended: bool,
        *,
        commit: bool = False,
    ) -> Patient:
        try:
            updated = await self.patient_repo.increment_attendance_counter(
                patient_id=patient_id,
                attended=attended,
            )
            if not updated:
                raise ServiceError(status_code=404, detail="Patient not found")

            if commit:
                await self.db.commit()
                await self.db.refresh(updated)

            logger.info(
                "Updated attendance counter patient_id=%s attended=%s",
                patient_id,
                attended,
            )
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating attendance counter patient_id=%s", patient_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc