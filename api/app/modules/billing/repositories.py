from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.billing.models import (
    BillingCharge,
    PatientAccount,
    Payment,
    PaymentAllocation,
)
from app.shared.enums import (
    BillingSourceType,
    PaymentCoverageStatus,
    PaymentStatus,
)


class BillingRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # --- PAYMENTS ---
    async def get_payment_by_id(
        self,
        payment_id: int,
        *,
        for_update: bool = False,
    ) -> Payment | None:
        stmt = (
            select(Payment)
            .options(selectinload(Payment.allocations))
            .where(Payment.id == payment_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_payments(
        self,
        *,
        patient_id: int | None = None,
        status: PaymentStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Payment]:
        stmt = (
            select(Payment)
            .options(selectinload(Payment.allocations))
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .offset(offset)
            .limit(limit)
        )
        if patient_id is not None:
            stmt = stmt.where(Payment.patient_id == patient_id)
        if status is not None:
            stmt = stmt.where(Payment.status == status)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_payment(self, data: dict[str, Any]) -> Payment:
        payment = Payment(**data)
        self.db.add(payment)
        await self.db.flush()
        result = await self.db.execute(
            select(Payment)
            .options(selectinload(Payment.allocations))
            .where(Payment.id == payment.id)
        )
        return result.scalar_one()

    async def update_payment(
        self,
        payment: Payment,
        data: dict[str, Any],
    ) -> Payment:
        for key, value in data.items():
            setattr(payment, key, value)
        await self.db.flush()
        result = await self.db.execute(
            select(Payment)
            .options(selectinload(Payment.allocations))
            .where(Payment.id == payment.id)
        )
        return result.scalar_one()

    # --- BILLING CHARGES ---
    async def get_charge_by_source(
        self,
        source_type: BillingSourceType,
        source_id: int,
        *,
        for_update: bool = False,
    ) -> BillingCharge | None:
        stmt = select(BillingCharge).where(
            BillingCharge.source_type == source_type,
            BillingCharge.source_id == source_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_charges_by_patient(
        self,
        patient_id: int,
        *,
        coverage_status: PaymentCoverageStatus | None = None,
        for_update: bool = False,
    ) -> list[BillingCharge]:
        stmt = (
            select(BillingCharge)
            .where(BillingCharge.patient_id == patient_id)
            .order_by(BillingCharge.created_at.asc(), BillingCharge.id.asc())
        )
        if coverage_status is not None:
            stmt = stmt.where(BillingCharge.coverage_status == coverage_status)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_charge(self, data: dict[str, Any]) -> BillingCharge:
        charge = BillingCharge(**data)
        self.db.add(charge)
        await self.db.flush()
        return charge

    async def update_charge(
        self,
        charge: BillingCharge,
        data: dict[str, Any],
    ) -> BillingCharge:
        for key, value in data.items():
            setattr(charge, key, value)
        await self.db.flush()
        return charge

    # --- PATIENT ACCOUNTS ---
    async def get_account_by_patient_id(
        self,
        patient_id: int,
        *,
        for_update: bool = False,
    ) -> PatientAccount | None:
        stmt = select(PatientAccount).where(PatientAccount.patient_id == patient_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_account(self, data: dict[str, Any]) -> PatientAccount:
        account = PatientAccount(**data)
        self.db.add(account)
        await self.db.flush()
        return account

    async def update_account(
        self,
        account: PatientAccount,
        data: dict[str, Any],
    ) -> PatientAccount:
        for key, value in data.items():
            setattr(account, key, value)
        await self.db.flush()
        return account

    # --- PAYMENT ALLOCATIONS ---
    async def create_allocation(self, data: dict[str, Any]) -> PaymentAllocation:
        allocation = PaymentAllocation(**data)
        self.db.add(allocation)
        await self.db.flush()
        return allocation