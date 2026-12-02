from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing.models import BillingCharge, PatientAccount, Payment
from app.modules.billing.repositories import BillingRepository
from app.modules.billing.schemas import (
    AdminPaymentCreate,
    PatientAccountResponse,
    PatientBillingSummaryResponse,
    PaymentDecisionResponse,
    PaymentRejectRequest,
    PaymentReportCreate,
    PaymentResponse,
)
from app.shared.enums import (
    BillingSourceType,
    BillingTargetType,
    PaymentCoverageStatus,
    PaymentStatus,
)


class BillingService:
    def __init__(self, db: AsyncSession, billing_repo: BillingRepository) -> None:
        self.db = db
        self.billing_repo = billing_repo

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    async def _get_account_or_404(
        self,
        patient_id: int,
        *,
        for_update: bool = False,
    ) -> PatientAccount:
        account = await self.billing_repo.get_account_by_patient_id(
            patient_id,
            for_update=for_update,
        )
        if account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient billing account not found.",
            )
        return account

    # --- ACCOUNT INITIALIZATION ---
    async def initialize_account_for_patient(
        self,
        patient_id: int,
    ) -> PatientAccountResponse:
        """Creates the initial billing account when a patient registers."""
        account = await self.billing_repo.create_account(
            {
                "patient_id": patient_id,
                "total_charges": Decimal("0.00"),
                "total_paid": Decimal("0.00"),
                "balance_due": Decimal("0.00"),
                "credit_balance": Decimal("0.00"),
            }
        )
        await self.db.flush()
        return PatientAccountResponse.model_validate(account)

    # --- PAYMENTS ---
    async def report_payment(
        self,
        patient_id: int,
        payload: PaymentReportCreate,
    ) -> PaymentResponse:
        """Registers a payment reported by a patient in PENDING status."""
        await self._get_account_or_404(patient_id)
        payment = await self.billing_repo.create_payment(
            {
                "patient_id": patient_id,
                "recorded_by_admin_id": None,
                "reviewed_by_admin_id": None,
                "amount": payload.amount,
                "payment_method": payload.payment_method,
                "status": PaymentStatus.PENDING,
                "reference_code": payload.reference_code,
                "notes": payload.notes,
                "paid_at": None,
                "reviewed_at": None,
            }
        )
        await self.db.commit()
        refreshed = await self.billing_repo.get_payment_by_id(payment.id)
        assert refreshed is not None
        return PaymentResponse.model_validate(refreshed)

    async def create_admin_payment(
        self,
        admin_id: int,
        payload: AdminPaymentCreate,
    ) -> PaymentDecisionResponse:
        """Registers a direct admin payment as APPROVED and applies coverage."""
        now = self._now()
        account = await self._get_account_or_404(
            payload.patient_id,
            for_update=True,
        )
        payment = await self.billing_repo.create_payment(
            {
                "patient_id": payload.patient_id,
                "recorded_by_admin_id": admin_id,
                "reviewed_by_admin_id": admin_id,
                "amount": payload.amount,
                "payment_method": payload.payment_method,
                "status": PaymentStatus.APPROVED,
                "reference_code": payload.reference_code,
                "notes": payload.notes,
                "paid_at": now,
                "reviewed_at": now,
            }
        )
        await self._apply_approved_funds(
            account=account,
            payment=payment,
            funds_added=payload.amount,
            paid_at=now,
        )
        await self.db.commit()
        final_payment = await self.billing_repo.get_payment_by_id(payment.id)
        final_account = await self._get_account_or_404(payload.patient_id)
        assert final_payment is not None
        return PaymentDecisionResponse(
            payment=PaymentResponse.model_validate(final_payment),
            account=PatientAccountResponse.model_validate(final_account),
        )

    async def approve_payment(
        self,
        payment_id: int,
        admin_id: int,
    ) -> PaymentDecisionResponse:
        """Approves a PENDING payment, updates balance, and settles full charges."""
        payment = await self.billing_repo.get_payment_by_id(payment_id, for_update=True)
        if payment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found.",
            )
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payment is already in {payment.status.value} status.",
            )

        now = self._now()
        account = await self._get_account_or_404(
            payment.patient_id,
            for_update=True,
        )
        await self.billing_repo.update_payment(
            payment,
            {
                "status": PaymentStatus.APPROVED,
                "reviewed_by_admin_id": admin_id,
                "reviewed_at": now,
                "paid_at": now,
            },
        )
        await self._apply_approved_funds(
            account=account,
            payment=payment,
            funds_added=payment.amount,
            paid_at=now,
        )
        await self.db.commit()
        final_payment = await self.billing_repo.get_payment_by_id(payment.id)
        final_account = await self._get_account_or_404(payment.patient_id)
        assert final_payment is not None
        return PaymentDecisionResponse(
            payment=PaymentResponse.model_validate(final_payment),
            account=PatientAccountResponse.model_validate(final_account),
        )

    async def reject_payment(
        self,
        payment_id: int,
        admin_id: int,
        payload: PaymentRejectRequest,
    ) -> PaymentDecisionResponse:
        """Rejects a PENDING payment without modifying balances or charges."""
        payment = await self.billing_repo.get_payment_by_id(payment_id, for_update=True)
        if payment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found.",
            )
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payment is already in {payment.status.value} status.",
            )

        now = self._now()
        await self.billing_repo.update_payment(
            payment,
            {
                "status": PaymentStatus.REJECTED,
                "reviewed_by_admin_id": admin_id,
                "reviewed_at": now,
                "rejection_reason": payload.rejection_reason,
            },
        )
        await self.db.commit()
        final_payment = await self.billing_repo.get_payment_by_id(payment.id)
        final_account = await self._get_account_or_404(payment.patient_id)
        assert final_payment is not None
        return PaymentDecisionResponse(
            payment=PaymentResponse.model_validate(final_payment),
            account=PatientAccountResponse.model_validate(final_account),
        )

    # --- CHARGES & ACCOUNT SYNC ---
    async def register_charge(
        self,
        *,
        patient_id: int,
        source_type: BillingSourceType,
        source_id: int,
        description: str,
        amount: Decimal,
    ) -> BillingCharge:
        """Creates a patient charge and settles it if credit balance is sufficient."""
        if amount <= Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Charge amount must be greater than zero.",
            )

        existing = await self.billing_repo.get_charge_by_source(source_type, source_id)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A charge is already registered for this source.",
            )

        account = await self._get_account_or_404(patient_id, for_update=True)
        charge = await self.billing_repo.create_charge(
            {
                "patient_id": patient_id,
                "source_type": source_type,
                "source_id": source_id,
                "description": description,
                "amount": amount,
                "coverage_status": PaymentCoverageStatus.UNPAID,
                "paid_at": None,
            }
        )

        new_total_charges = account.total_charges + amount
        new_credit = account.credit_balance
        new_balance_due = account.balance_due

        if new_credit >= amount:
            new_credit -= amount
            charge = await self.billing_repo.update_charge(
                charge,
                {
                    "coverage_status": PaymentCoverageStatus.PAID,
                    "paid_at": self._now(),
                },
            )
            await self.billing_repo.create_allocation(
                {
                    "payment_id": None,
                    "patient_id": patient_id,
                    "target_type": BillingTargetType.CHARGE,
                    "billing_charge_id": charge.id,
                    "amount": amount,
                }
            )
        else:
            new_balance_due += amount

        await self.billing_repo.update_account(
            account,
            {
                "total_charges": new_total_charges,
                "balance_due": new_balance_due,
                "credit_balance": new_credit,
            },
        )
        await self.db.flush()
        return charge

    async def cancel_charge(
        self,
        *,
        source_type: BillingSourceType,
        source_id: int,
    ) -> BillingCharge | None:
        """Adjusts the account when a charge source is canceled."""
        charge = await self.billing_repo.get_charge_by_source(
            source_type,
            source_id,
            for_update=True,
        )
        if charge is None:
            return None

        account = await self._get_account_or_404(
            charge.patient_id,
            for_update=True,
        )
        new_total_charges = max(Decimal("0.00"), account.total_charges - charge.amount)
        new_balance_due = account.balance_due
        new_credit = account.credit_balance

        if charge.coverage_status == PaymentCoverageStatus.UNPAID:
            new_balance_due = max(Decimal("0.00"), account.balance_due - charge.amount)
        elif charge.coverage_status == PaymentCoverageStatus.PAID:
            new_credit = account.credit_balance + charge.amount

        await self.billing_repo.update_account(
            account,
            {
                "total_charges": new_total_charges,
                "balance_due": new_balance_due,
                "credit_balance": new_credit,
            },
        )
        await self.db.delete(charge)
        await self.db.flush()
        return charge

    # --- QUERIES ---
    async def get_patient_summary(
        self,
        patient_id: int,
        *,
        status_filter: PaymentStatus | None = None,
    ) -> PatientBillingSummaryResponse:
        """Returns account, unpaid/paid charges, and payments for a patient."""
        account = await self._get_account_or_404(patient_id)
        charges = await self.billing_repo.list_charges_by_patient(patient_id)
        payments = await self.billing_repo.list_payments(
            patient_id=patient_id,
            status=status_filter,
        )

        unpaid = [
            c for c in charges if c.coverage_status == PaymentCoverageStatus.UNPAID
        ]
        paid = [c for c in charges if c.coverage_status == PaymentCoverageStatus.PAID]

        return PatientBillingSummaryResponse(
            patient_id=patient_id,
            account=PatientAccountResponse.model_validate(account),
            unpaid_charges=unpaid,  # type: ignore[arg-type]
            paid_charges=paid,  # type: ignore[arg-type]
            payments=[PaymentResponse.model_validate(p) for p in payments],
        )

    async def list_payments_for_admin(
        self,
        *,
        patient_id: int | None = None,
        status_filter: PaymentStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[PaymentResponse]:
        """Lists payments for admin review and auditing."""
        payments = await self.billing_repo.list_payments(
            patient_id=patient_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
        return [PaymentResponse.model_validate(p) for p in payments]

    # --- INTERNAL COVERAGE ENGINE ---
    async def _apply_approved_funds(
        self,
        *,
        account: PatientAccount,
        payment: Payment,
        funds_added: Decimal,
        paid_at: datetime,
    ) -> None:
        """Adds approved funds and settles full charges when enough balance is available."""
        available = account.credit_balance + funds_added
        new_total_paid = account.total_paid + funds_added
        new_balance_due = account.balance_due

        unpaid_charges = await self.billing_repo.list_charges_by_patient(
            account.patient_id,
            coverage_status=PaymentCoverageStatus.UNPAID,
            for_update=True,
        )

        for charge in unpaid_charges:
            if available >= charge.amount:
                available -= charge.amount
                new_balance_due = max(Decimal("0.00"), new_balance_due - charge.amount)
                await self.billing_repo.update_charge(
                    charge,
                    {
                        "coverage_status": PaymentCoverageStatus.PAID,
                        "paid_at": paid_at,
                    },
                )
                await self.billing_repo.create_allocation(
                    {
                        "payment_id": payment.id,
                        "patient_id": account.patient_id,
                        "target_type": BillingTargetType.CHARGE,
                        "billing_charge_id": charge.id,
                        "amount": charge.amount,
                    }
                )

        if available > Decimal("0.00"):
            await self.billing_repo.create_allocation(
                {
                    "payment_id": payment.id,
                    "patient_id": account.patient_id,
                    "target_type": BillingTargetType.CREDIT,
                    "billing_charge_id": None,
                    "amount": available,
                }
            )

        await self.billing_repo.update_account(
            account,
            {
                "total_paid": new_total_paid,
                "balance_due": new_balance_due,
                "credit_balance": available,
            },
        )