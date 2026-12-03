from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.modules.treatment_plans.models import TreatmentPlan, TreatmentPlanItem
from app.shared.enums import TreatmentPlanItemStatus, TreatmentPlanStatus


class TreatmentPlanRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(
        self,
        plan_id: int,
        *,
        for_update: bool = False,
    ) -> TreatmentPlan | None:
        stmt = (
            select(TreatmentPlan)
            .options(selectinload(TreatmentPlan.items))
            .where(TreatmentPlan.id == plan_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_item_by_id(
        self,
        item_id: int,
        *,
        for_update: bool = False,
    ) -> TreatmentPlanItem | None:
        stmt = select(TreatmentPlanItem).where(TreatmentPlanItem.id == item_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_plan_for_patient(self, patient_id: int) -> TreatmentPlan | None:
        stmt = (
            select(TreatmentPlan)
            .options(selectinload(TreatmentPlan.items))
            .where(
                TreatmentPlan.patient_id == patient_id,
                TreatmentPlan.status == TreatmentPlanStatus.ACTIVE,
            )
            .order_by(TreatmentPlan.id.desc())
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_plans(
        self,
        *,
        patient_id: int | None = None,
        status: TreatmentPlanStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[TreatmentPlan]:
        stmt = (
            select(TreatmentPlan)
            .options(selectinload(TreatmentPlan.items))
            .order_by(TreatmentPlan.id.desc())
        )
        if patient_id is not None:
            stmt = stmt.where(TreatmentPlan.patient_id == patient_id)
        if status is not None:
            stmt = stmt.where(TreatmentPlan.status == status)
        stmt = stmt.offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_plan(self, data: dict) -> TreatmentPlan:
        plan = TreatmentPlan(**data)
        self.db.add(plan)
        await self.db.flush()
        return plan

    async def create_item(self, data: dict) -> TreatmentPlanItem:
        item = TreatmentPlanItem(**data)
        self.db.add(item)
        await self.db.flush()
        return item

    async def update_plan(self, plan: TreatmentPlan, fields: dict) -> TreatmentPlan:
        for key, value in fields.items():
            setattr(plan, key, value)
        await self.db.flush()
        return plan

    async def update_item(self, item: TreatmentPlanItem, fields: dict) -> TreatmentPlanItem:
        for key, value in fields.items():
            setattr(item, key, value)
        await self.db.flush()
        return item

    async def recalculate_total_amount(self, plan_id: int) -> Decimal:
        stmt = select(TreatmentPlanItem).where(TreatmentPlanItem.treatment_plan_id == plan_id)
        result = await self.db.execute(stmt)
        items = list(result.scalars().all())

        total = sum(
            (
                item.subtotal
                for item in items
                if item.clinical_status != TreatmentPlanItemStatus.CANCELLED
            ),
            Decimal("0.00"),
        )
        plan = await self.get_by_id(plan_id)
        if plan is not None:
            plan.total_amount = total
            await self.db.flush()
        return total

    async def list_items_by_plan_id(self, plan_id: int) -> list[TreatmentPlanItem]:
        stmt = (
            select(TreatmentPlanItem)
            .where(TreatmentPlanItem.treatment_plan_id == plan_id)
            .order_by(TreatmentPlanItem.id.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def delete_item(self, item: TreatmentPlanItem) -> None:
        await self.db.delete(item)
        await self.db.flush()