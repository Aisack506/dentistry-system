from decimal import Decimal
from sqlalchemy import Enum, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.shared.enums import TreatmentPlanItemStatus, TreatmentPlanStatus
from app.shared.mixins import TimestampMixin


class TreatmentPlan(TimestampMixin, Base):
    __tablename__ = "treatment_plans"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    patient_id: Mapped[int] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_doctor_id: Mapped[int] = mapped_column(
        ForeignKey("doctors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[TreatmentPlanStatus] = mapped_column(
        Enum(TreatmentPlanStatus, name="treatment_plan_status_enum"),
        default=TreatmentPlanStatus.ACTIVE,
        server_default=TreatmentPlanStatus.ACTIVE.value,
        nullable=False,
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        server_default="0.00",
        nullable=False,
    )

    items = relationship("TreatmentPlanItem", back_populates="treatment_plan", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="treatment_plan")


class TreatmentPlanItem(TimestampMixin, Base):
    __tablename__ = "treatment_plan_items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    treatment_plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    procedure_id: Mapped[int] = mapped_column(
        ForeignKey("procedures.id", ondelete="RESTRICT"),
        nullable=False,
    )
    specialty_id: Mapped[int] = mapped_column(
        ForeignKey("specialties.id", ondelete="RESTRICT"),
        nullable=False,
    )
    odontogram_entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("odontogram_entries.id", ondelete="SET NULL"),
        nullable=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    clinical_status: Mapped[TreatmentPlanItemStatus] = mapped_column(
        Enum(TreatmentPlanItemStatus, name="treatment_plan_item_status_enum"),
        default=TreatmentPlanItemStatus.PENDING,
        server_default=TreatmentPlanItemStatus.PENDING.value,
        nullable=False,
    )

    treatment_plan = relationship("TreatmentPlan", back_populates="items")