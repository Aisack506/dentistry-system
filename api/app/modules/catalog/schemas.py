from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class SpecialtyBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class SpecialtyCreate(SpecialtyBase):
    pass


class SpecialtyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class SpecialtyResponse(SpecialtyBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


class ProcedureBase(BaseModel):
    specialty_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1, max_length=160)
    default_duration_minutes: int = Field(..., gt=0)
    base_price: Decimal = Field(..., ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    requires_evaluation: bool = True
    is_active: bool = True


class ProcedureCreate(ProcedureBase):
    pass


class ProcedureUpdate(BaseModel):
    specialty_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    default_duration_minutes: int | None = Field(default=None, gt=0)
    base_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    requires_evaluation: bool | None = None
    is_active: bool | None = None


class ProcedureResponse(ProcedureBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    specialty: SpecialtyResponse | None = None