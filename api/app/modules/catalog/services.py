import logging
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ServiceError
from app.modules.catalog.models import Procedure, Specialty
from app.modules.catalog.repositories import CatalogRepository
from app.modules.catalog.schemas import (
    ProcedureCreate,
    ProcedureUpdate,
    SpecialtyCreate,
    SpecialtyUpdate,
)

logger = logging.getLogger(__name__)


class CatalogService:
    def __init__(
        self,
        db: AsyncSession,
        catalog_repo: CatalogRepository,
    ):
        self.db = db
        self.catalog_repo = catalog_repo

    @staticmethod
    def _validate_procedure_values(
        *,
        duration_minutes: int | None = None,
        base_price: Decimal | None = None,
    ) -> None:
        if duration_minutes is not None and duration_minutes <= 0:
            raise ServiceError(
                status_code=422,
                detail="default_duration_minutes must be greater than 0",
            )
        if base_price is not None and base_price < Decimal("0.00"):
            raise ServiceError(
                status_code=422,
                detail="base_price must be greater than or equal to 0",
            )

    # SPECIALTIES
    async def get_specialty(
        self,
        specialty_id: int,
        *,
        include_procedures: bool = False,
    ) -> Specialty:
        specialty = await self.catalog_repo.get_specialty_by_id(
            specialty_id,
            include_procedures=include_procedures,
        )
        if not specialty:
            raise ServiceError(status_code=404, detail="Specialty not found")
        return specialty

    async def list_specialties(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        include_procedures: bool = False,
    ) -> list[Specialty]:
        return await self.catalog_repo.list_specialties(
            offset=skip,
            limit=limit,
            include_procedures=include_procedures,
        )

    async def create_specialty(
        self,
        payload: SpecialtyCreate,
        *,
        commit: bool = True,
    ) -> Specialty:
        try:
            name = payload.name.strip()
            if not name:
                raise ServiceError(status_code=422, detail="Specialty name cannot be empty")

            existing = await self.catalog_repo.get_specialty_by_name(name)
            if existing is not None:
                raise ServiceError(
                    status_code=409,
                    detail="Specialty with this name already exists",
                )

            data = {
                "name": name,
                "description": payload.description,
            }
            specialty = await self.catalog_repo.create_specialty(data)

            if commit:
                await self.db.commit()
                hydrated = await self.catalog_repo.get_specialty_by_id(specialty.id)
                logger.info("Specialty created specialty_id=%s", specialty.id)
                return hydrated  # type: ignore[return-value]

            await self.db.flush()
            return specialty
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating specialty name=%s: %s", payload.name, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating specialty (duplicate name)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating specialty name=%s", payload.name)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_specialty(
        self,
        specialty_id: int,
        payload: SpecialtyUpdate,
        *,
        commit: bool = True,
    ) -> Specialty:
        raw_data = payload.model_dump(exclude_unset=True)
        try:
            current = await self.catalog_repo.get_specialty_by_id(specialty_id)
            if not current:
                raise ServiceError(status_code=404, detail="Specialty not found")

            if "name" in raw_data and raw_data["name"] is not None:
                cleaned_name = raw_data["name"].strip()
                if not cleaned_name:
                    raise ServiceError(status_code=422, detail="Specialty name cannot be empty")
                existing = await self.catalog_repo.get_specialty_by_name(cleaned_name)
                if existing is not None and existing.id != specialty_id:
                    raise ServiceError(
                        status_code=409,
                        detail="Specialty with this name already exists",
                    )
                raw_data["name"] = cleaned_name

            updated = await self.catalog_repo.update_specialty(specialty_id, raw_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Specialty not found")

            if commit:
                await self.db.commit()
                hydrated = await self.catalog_repo.get_specialty_by_id(specialty_id)
                logger.info("Specialty updated specialty_id=%s", specialty_id)
                return hydrated  # type: ignore[return-value]

            await self.db.flush()
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error updating specialty_id=%s: %s", specialty_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict updating specialty",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating specialty_id=%s", specialty_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_specialty(
        self,
        specialty_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            current = await self.catalog_repo.get_specialty_by_id(specialty_id)
            if not current:
                raise ServiceError(status_code=404, detail="Specialty not found")

            procedures_count = await self.catalog_repo.count_procedures_by_specialty(specialty_id)
            if procedures_count > 0:
                raise ServiceError(
                    status_code=409,
                    detail="Cannot delete specialty while procedures reference it",
                )

            deleted = await self.catalog_repo.delete_specialty(specialty_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Specialty not found")

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error deleting specialty_id=%s: %s", specialty_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Specialty is referenced by existing records",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error deleting specialty_id=%s", specialty_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    # PROCEDURES
    async def get_procedure(
        self,
        procedure_id: int,
        *,
        include_specialty: bool = True,
    ) -> Procedure:
        procedure = await self.catalog_repo.get_procedure_by_id(
            procedure_id,
            include_specialty=include_specialty,
        )
        if not procedure:
            raise ServiceError(status_code=404, detail="Procedure not found")
        return procedure

    async def list_procedures(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        specialty_id: int | None = None,
        only_active: bool = False,
    ) -> list[Procedure]:
        return await self.catalog_repo.list_procedures(
            offset=skip,
            limit=limit,
            specialty_id=specialty_id,
            only_active=only_active,
            include_specialty=True,
        )

    async def create_procedure(
        self,
        payload: ProcedureCreate,
        *,
        commit: bool = True,
    ) -> Procedure:
        try:
            name = payload.name.strip()
            if not name:
                raise ServiceError(status_code=422, detail="Procedure name cannot be empty")

            self._validate_procedure_values(
                duration_minutes=payload.default_duration_minutes,
                base_price=payload.base_price,
            )

            specialty = await self.catalog_repo.get_specialty_by_id(payload.specialty_id)
            if not specialty:
                raise ServiceError(status_code=404, detail="Specialty not found")

            data = {
                "specialty_id": payload.specialty_id,
                "name": name,
                "default_duration_minutes": payload.default_duration_minutes,
                "base_price": payload.base_price,
                "requires_evaluation": payload.requires_evaluation,
                "is_active": payload.is_active,
            }
            procedure = await self.catalog_repo.create_procedure(data)

            if commit:
                await self.db.commit()
                hydrated = await self.catalog_repo.get_procedure_by_id(
                    procedure.id,
                    include_specialty=True,
                )
                logger.info("Procedure created procedure_id=%s", procedure.id)
                return hydrated  # type: ignore[return-value]

            await self.db.flush()
            return procedure
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating procedure name=%s: %s", payload.name, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating procedure (invalid specialty or constraint)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating procedure name=%s", payload.name)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_procedure(
        self,
        procedure_id: int,
        payload: ProcedureUpdate,
        *,
        commit: bool = True,
    ) -> Procedure:
        raw_data = payload.model_dump(exclude_unset=True)
        try:
            current = await self.catalog_repo.get_procedure_by_id(
                procedure_id,
                include_specialty=False,
            )
            if not current:
                raise ServiceError(status_code=404, detail="Procedure not found")

            if "name" in raw_data and raw_data["name"] is not None:
                cleaned_name = raw_data["name"].strip()
                if not cleaned_name:
                    raise ServiceError(status_code=422, detail="Procedure name cannot be empty")
                raw_data["name"] = cleaned_name

            self._validate_procedure_values(
                duration_minutes=raw_data.get("default_duration_minutes"),
                base_price=raw_data.get("base_price"),
            )

            if "specialty_id" in raw_data and raw_data["specialty_id"] is not None:
                specialty = await self.catalog_repo.get_specialty_by_id(raw_data["specialty_id"])
                if not specialty:
                    raise ServiceError(status_code=404, detail="Specialty not found")

            updated = await self.catalog_repo.update_procedure(procedure_id, raw_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Procedure not found")

            if commit:
                await self.db.commit()
                hydrated = await self.catalog_repo.get_procedure_by_id(
                    procedure_id,
                    include_specialty=True,
                )
                logger.info("Procedure updated procedure_id=%s", procedure_id)
                return hydrated  # type: ignore[return-value]

            await self.db.flush()
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error updating procedure_id=%s: %s", procedure_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict updating procedure (invalid specialty or constraint)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating procedure_id=%s", procedure_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_procedure(
        self,
        procedure_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            current = await self.catalog_repo.get_procedure_by_id(
                procedure_id,
                include_specialty=False,
            )
            if not current:
                raise ServiceError(status_code=404, detail="Procedure not found")

            deleted = await self.catalog_repo.delete_procedure(procedure_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Procedure not found")

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error deleting procedure_id=%s: %s", procedure_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Procedure is referenced by existing records",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error deleting procedure_id=%s", procedure_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc