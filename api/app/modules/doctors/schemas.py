from datetime import date, time
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DoctorScheduleItem(BaseModel):
    day_of_week: int = Field(..., ge=0, le=6, description="0=Monday .. 6=Sunday")
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_time_range(self) -> "DoctorScheduleItem":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class DoctorScheduleResponse(DoctorScheduleItem):
    model_config = ConfigDict(from_attributes=True)
    id: int


class SpecialtySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None = None


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool


class DoctorCreate(BaseModel):
    user_id: int = Field(..., gt=0)
    bio: str | None = Field(default=None, max_length=2000)
    is_active: bool = True
    specialty_ids: list[int] = Field(default_factory=list)
    schedules: list[DoctorScheduleItem] = Field(default_factory=list)


class DoctorUpdate(BaseModel):
    bio: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    specialty_ids: list[int] | None = None
    schedules: list[DoctorScheduleItem] | None = None


class DoctorProfileUpdate(BaseModel):
    bio: str | None = Field(default=None, max_length=2000)


class DoctorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    bio: str | None = None
    is_active: bool
    user: UserSummary | None = None
    specialties: list[SpecialtySummary] = Field(default_factory=list)
    schedules: list[DoctorScheduleResponse] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def extract_specialties(cls, data):
        # Si viene un ORM Doctor con DoctorSpecialty, extrae .specialty para SpecialtySummary
        if hasattr(data, "specialties") and not isinstance(data, dict):
            specialties = [
                assoc.specialty
                for assoc in getattr(data, "specialties", [])
                if getattr(assoc, "specialty", None) is not None
            ]
            return {
                "id": data.id,
                "user_id": data.user_id,
                "bio": data.bio,
                "is_active": data.is_active,
                "user": getattr(data, "user", None),
                "specialties": specialties,
                "schedules": list(getattr(data, "schedules", []) or []),
            }
        return data

class TimeSlot(BaseModel):
    start_time: time
    end_time: time


class DailyAvailability(BaseModel):
    date: date
    day_of_week: int = Field(..., ge=0, le=6, description="0=Monday .. 6=Sunday")
    slots: list[TimeSlot] = Field(default_factory=list)


class DoctorAvailabilityResponse(BaseModel):
    doctor_id: int
    start_date: date
    end_date: date
    is_doctor_active: bool
    days: list[DailyAvailability] = Field(default_factory=list)


class ScheduleExceptionCreate(BaseModel):
    date: date
    start_time: time
    end_time: time
    is_available: bool = False
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_time_range(self) -> "ScheduleExceptionCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class ScheduleExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int | None = None
    date: date
    start_time: time
    end_time: time
    is_available: bool
    reason: str | None = None