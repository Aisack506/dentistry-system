from datetime import date
from pydantic import BaseModel, ConfigDict, Field


class PatientBase(BaseModel):
    birth_date: date | None = Field(
        default=None,
        description="Patient's date of birth (YYYY-MM-DD).",
    )


class PatientCreate(PatientBase):
    user_id: int = Field(
        ...,
        gt=0,
        description="ID of the user in the users table that owns this profile.",
    )


class PatientUpdate(BaseModel):
    birth_date: date | None = Field(
        default=None,
        description="Updated date of birth for the patient.",
    )


class PatientResponse(PatientBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Unique identifier of the patient record.")
    user_id: int = Field(description="Identifier of the associated user.")
    attended_count: int = Field(description="Number of appointments the patient attended.")
    no_show_count: int = Field(description="Number of recorded no-shows for the patient.")