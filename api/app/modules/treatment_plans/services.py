import logging
from decimal import Decimal
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ServiceError
from app.modules.doctors.repositories import DoctorRepository
from app.modules.patients.repositories import PatientRepository
from app.modules.treatment_plans.models import TreatmentPlan, TreatmentPlanItem
from app.modules.treatment_plans.repositories import TreatmentPlanRepository
from app.modules.treatment_plans.schemas import (
    TreatmentPlanCreate,
    TreatmentPlanItemCreate,
    TreatmentPlanItemResponse,
    TreatmentPlanItemUpdate,
    TreatmentPlanResponse,
    TreatmentPlanStatusUpdate,
)
from app.shared.enums import TreatmentPlanItemStatus, TreatmentPlanStatus

logger = logging.getLogger(__name__)

_ALLOWED_PLAN_TRANSITIONS: dict[TreatmentPlanStatus, set[TreatmentPlanStatus]] = {
    TreatmentPlanStatus.ACTIVE: {
        TreatmentPlanStatus.ACTIVE,
        TreatmentPlanStatus.COMPLETED,
        TreatmentPlanStatus.CANCELLED,
    },
    TreatmentPlanStatus.COMPLETED: {
        TreatmentPlanStatus.COMPLETED,
    },
    TreatmentPlanStatus.CANCELLED: {
        TreatmentPlanStatus.CANCELLED,
    },
}

_ALLOWED_ITEM_TRANSITIONS: dict[TreatmentPlanItemStatus, set[TreatmentPlanItemStatus]] = {
    TreatmentPlanItemStatus.PENDING: {
        TreatmentPlanItemStatus.PENDING,
        TreatmentPlanItemStatus.IN_PROGRESS,
        TreatmentPlanItemStatus.COMPLETED,
        TreatmentPlanItemStatus.CANCELLED,
    },
    TreatmentPlanItemStatus.IN_PROGRESS: {
        TreatmentPlanItemStatus.IN_PROGRESS,
        TreatmentPlanItemStatus.COMPLETED,
        TreatmentPlanItemStatus.CANCELLED,
    },
    TreatmentPlanItemStatus.COMPLETED: {
        TreatmentPlanItemStatus.COMPLETED,
    },
    TreatmentPlanItemStatus.CANCELLED: {
        TreatmentPlanItemStatus.CANCELLED,
    },
}


class TreatmentPlanService:
    def __init__(
        self,
        db: AsyncSession,
        plan_repo: TreatmentPlanRepository,
        patient_repo: PatientRepository,
        doctor_repo: DoctorRepository,
    ):
        self.db = db
        self.repo = plan_repo
        self.patient_repo = patient_repo
        self.doctor_repo = doctor_repo

    async def _get_plan_or_404(
        self,
        plan_id: int,
        *,
        for_update: bool = False,
    ) -> TreatmentPlan:
        plan = await self.repo.get_by_id(plan_id, for_update=for_update)
        if plan is None:
            raise ServiceError(status_code=404, detail="Treatment plan not found")
        return plan

    async def _get_item_or_404(
        self,
        item_id: int,
        *,
        for_update: bool = False,
    ) -> TreatmentPlanItem:
        item = await self.repo.get_item_by_id(item_id, for_update=for_update)
        if item is None:
            raise ServiceError(status_code=404, detail="Treatment plan item not found")
        return item

    @staticmethod
    def _calculate_subtotal(quantity: int, unit_price: Decimal) -> Decimal:
        return (unit_price * Decimal(quantity)).quantize(Decimal("0.01"))

    @staticmethod
    def _validate_plan_transition(
        current: TreatmentPlanStatus,
        next_status: TreatmentPlanStatus,
    ) -> None:
        if next_status == TreatmentPlanStatus.DRAFT or current == TreatmentPlanStatus.DRAFT:
            raise ServiceError(
                status_code=422,
                detail="DRAFT status is not supported for treatment plans",
            )
        if next_status not in _ALLOWED_PLAN_TRANSITIONS.get(current, set()):
            raise ServiceError(
                status_code=409,
                detail=f"Cannot transition treatment plan from {current.value} to {next_status.value}",
            )

    @staticmethod
    def _validate_item_transition(
        current: TreatmentPlanItemStatus,
        next_status: TreatmentPlanItemStatus,
    ) -> None:
        if next_status not in _ALLOWED_ITEM_TRANSITIONS.get(current, set()):
            raise ServiceError(
                status_code=409,
                detail=f"Cannot transition item from {current.value} to {next_status.value}",
            )

    async def create_treatment_plan(
        self,
        payload: TreatmentPlanCreate,
        *,
        doctor_id: int,
        commit: bool = True,
    ) -> TreatmentPlanResponse:
        try:
            if payload.status == TreatmentPlanStatus.DRAFT:
                raise ServiceError(
                    status_code=422,
                    detail="DRAFT status is not supported for treatment plans",
                )

            patient = await self.patient_repo.get_by_id(payload.patient_id)
            if patient is None:
                raise ServiceError(status_code=404, detail="Patient not found")

            doctor = await self.doctor_repo.get_by_id(doctor_id)
            if doctor is None:
                raise ServiceError(status_code=404, detail="Doctor profile not found")

            if payload.status == TreatmentPlanStatus.ACTIVE:
                existing_active = await self.repo.get_active_plan_for_patient(payload.patient_id)
                if existing_active is not None:
                    raise ServiceError(
                        status_code=409,
                        detail="Patient already has an ACTIVE treatment plan",
                    )

            total_amount = Decimal("0.00")
            prepared_items: list[dict] = []
            for item_in in payload.items:
                subtotal = self._calculate_subtotal(item_in.quantity, item_in.unit_price)
                total_amount += subtotal
                prepared_items.append(
                    {
                        "procedure_id": item_in.procedure_id,
                        "specialty_id": item_in.specialty_id,
                        "odontogram_entry_id": item_in.odontogram_entry_id,
                        "quantity": item_in.quantity,
                        "unit_price": item_in.unit_price,
                        "subtotal": subtotal,
                        "clinical_status": TreatmentPlanItemStatus.PENDING,
                    }
                )

            plan = await self.repo.create_plan(
                {
                    "patient_id": payload.patient_id,
                    "created_by_doctor_id": doctor.id,
                    "status": payload.status,
                    "total_amount": total_amount.quantize(Decimal("0.01")),
                }
            )

            for item_data in prepared_items:
                await self.repo.create_item(
                    {
                        "treatment_plan_id": plan.id,
                        **item_data,
                    }
                )

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(plan.id)
                assert refreshed is not None
                logger.info(
                    "Treatment plan created plan_id=%s patient_id=%s doctor_id=%s",
                    plan.id,
                    payload.patient_id,
                    doctor.id,
                )
                return TreatmentPlanResponse.model_validate(refreshed)

            await self.db.flush()
            refreshed = await self.repo.get_by_id(plan.id)
            assert refreshed is not None
            return TreatmentPlanResponse.model_validate(refreshed)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating treatment plan: %s", exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating treatment plan or invalid reference IDs",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating treatment plan")
            raise ServiceError(
                status_code=500,
                detail="Database transaction failed",
            ) from exc

    async def list_patient_plans_by_user(
        self,
        user_id: int,
        *,
        status_filter: TreatmentPlanStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[TreatmentPlanResponse]:
        patient = await self.patient_repo.get_by_user_id(user_id)
        if patient is None:
            raise ServiceError(status_code=404, detail="Patient profile not found")

        plans = await self.repo.list_plans(
            patient_id=patient.id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
        return [TreatmentPlanResponse.model_validate(p) for p in plans]

    async def list_plans_admin_or_doctor(
        self,
        *,
        patient_id: int | None = None,
        status_filter: TreatmentPlanStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[TreatmentPlanResponse]:
        plans = await self.repo.list_plans(
            patient_id=patient_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
        return [TreatmentPlanResponse.model_validate(p) for p in plans]

    async def get_plan(self, plan_id: int) -> TreatmentPlanResponse:
        plan = await self._get_plan_or_404(plan_id)
        return TreatmentPlanResponse.model_validate(plan)

    async def get_patient_plan_by_user(
        self,
        plan_id: int,
        *,
        user_id: int,
    ) -> TreatmentPlanResponse:
        patient = await self.patient_repo.get_by_user_id(user_id)
        if patient is None:
            raise ServiceError(status_code=404, detail="Patient profile not found")

        plan = await self._get_plan_or_404(plan_id)
        if plan.patient_id != patient.id:
            raise ServiceError(
                status_code=403,
                detail="You are not allowed to view this treatment plan",
            )

        return TreatmentPlanResponse.model_validate(plan)

    async def list_my_active_plan_items(
        self,
        *,
        user_id: int,
        only_schedulable: bool = True,
    ) -> list[TreatmentPlanItemResponse]:
        patient = await self.patient_repo.get_by_user_id(user_id)
        if patient is None:
            raise ServiceError(status_code=404, detail="Patient profile not found")

        active_plan = await self.repo.get_active_plan_for_patient(patient.id)
        if active_plan is None:
            return []

        items = await self.repo.list_items_by_plan_id(active_plan.id)
        if only_schedulable:
            schedulable_statuses = {
                TreatmentPlanItemStatus.PENDING,
                TreatmentPlanItemStatus.IN_PROGRESS,
            }
            items = [item for item in items if item.clinical_status in schedulable_statuses]

        return [TreatmentPlanItemResponse.model_validate(item) for item in items]

    async def update_plan_status(
        self,
        plan_id: int,
        payload: TreatmentPlanStatusUpdate,
        *,
        commit: bool = True,
    ) -> TreatmentPlanResponse:
        try:
            plan = await self._get_plan_or_404(plan_id, for_update=True)
            self._validate_plan_transition(plan.status, payload.status)

            if payload.status == TreatmentPlanStatus.ACTIVE and plan.status != TreatmentPlanStatus.ACTIVE:
                existing_active = await self.repo.get_active_plan_for_patient(plan.patient_id)
                if existing_active is not None and existing_active.id != plan.id:
                    raise ServiceError(
                        status_code=409,
                        detail="Patient already has another ACTIVE treatment plan",
                    )

            await self.repo.update_plan(plan, {"status": payload.status})

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(plan.id)
                assert refreshed is not None
                return TreatmentPlanResponse.model_validate(refreshed)

            await self.db.flush()
            refreshed = await self.repo.get_by_id(plan.id)
            assert refreshed is not None
            return TreatmentPlanResponse.model_validate(refreshed)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating plan status plan_id=%s", plan_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def add_plan_item(
        self,
        plan_id: int,
        payload: TreatmentPlanItemCreate,
        *,
        commit: bool = True,
    ) -> TreatmentPlanItemResponse:
        try:
            plan = await self._get_plan_or_404(plan_id, for_update=True)
            if plan.status != TreatmentPlanStatus.ACTIVE:
                raise ServiceError(
                    status_code=409,
                    detail=f"Cannot add items to a {plan.status.value} treatment plan",
                )

            subtotal = self._calculate_subtotal(payload.quantity, payload.unit_price)
            item = await self.repo.create_item(
                {
                    "treatment_plan_id": plan.id,
                    "procedure_id": payload.procedure_id,
                    "specialty_id": payload.specialty_id,
                    "odontogram_entry_id": payload.odontogram_entry_id,
                    "quantity": payload.quantity,
                    "unit_price": payload.unit_price,
                    "subtotal": subtotal,
                    "clinical_status": TreatmentPlanItemStatus.PENDING,
                }
            )
            await self.repo.recalculate_total_amount(plan.id)

            if commit:
                await self.db.commit()
                await self.db.refresh(item)
                return TreatmentPlanItemResponse.model_validate(item)

            await self.db.flush()
            return TreatmentPlanItemResponse.model_validate(item)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            raise ServiceError(
                status_code=409,
                detail="Conflict adding item or invalid reference IDs",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error adding item to plan_id=%s", plan_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_plan_item(
        self,
        item_id: int,
        payload: TreatmentPlanItemUpdate,
        *,
        commit: bool = True,
    ) -> TreatmentPlanItemResponse:
        try:
            item = await self._get_item_or_404(item_id, for_update=True)
            plan = await self._get_plan_or_404(item.treatment_plan_id, for_update=True)

            next_status = (
                payload.clinical_status
                if payload.clinical_status is not None
                else item.clinical_status
            )
            self._validate_item_transition(item.clinical_status, next_status)

            next_quantity = payload.quantity if payload.quantity is not None else item.quantity
            next_unit_price = (
                payload.unit_price if payload.unit_price is not None else item.unit_price
            )
            next_subtotal = self._calculate_subtotal(next_quantity, next_unit_price)

            fields: dict = {
                "quantity": next_quantity,
                "unit_price": next_unit_price,
                "subtotal": next_subtotal,
                "clinical_status": next_status,
            }
            if payload.odontogram_entry_id is not None:
                fields["odontogram_entry_id"] = payload.odontogram_entry_id

            await self.repo.update_item(item, fields)
            await self.repo.recalculate_total_amount(plan.id)

            if commit:
                await self.db.commit()
                await self.db.refresh(item)
                return TreatmentPlanItemResponse.model_validate(item)

            await self.db.flush()
            return TreatmentPlanItemResponse.model_validate(item)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating item_id=%s", item_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_plan_item(
        self,
        item_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            item = await self._get_item_or_404(item_id, for_update=True)
            plan = await self._get_plan_or_404(item.treatment_plan_id, for_update=True)

            if plan.status != TreatmentPlanStatus.ACTIVE:
                raise ServiceError(
                    status_code=409,
                    detail=f"Cannot delete items from a {plan.status.value} treatment plan",
                )

            if item.clinical_status == TreatmentPlanItemStatus.COMPLETED:
                raise ServiceError(
                    status_code=409,
                    detail="Cannot delete a COMPLETED treatment plan item",
                )

            await self.repo.delete_item(item)
            await self.repo.recalculate_total_amount(plan.id)

            if commit:
                await self.db.commit()
                logger.info(
                    "Treatment plan item deleted item_id=%s plan_id=%s",
                    item_id,
                    plan.id,
                )
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error deleting item_id=%s: %s", item_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Cannot delete item because it is referenced by other records",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error deleting item_id=%s", item_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc