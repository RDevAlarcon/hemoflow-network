from datetime import date, datetime
from pydantic import BaseModel, Field
from typing import Literal

BloodGroup = Literal['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+']


class InstitutionalThresholdUpdate(BaseModel):
    minimum_stock: int = Field(ge=0, strict=True)


class UnitCreate(BaseModel):
    unit_id: str = Field(min_length=1, max_length=64)
    blood_group: str
    component: str
    extraction_date: date
    state: str = "disponible"
    owner_institution_code: str = "999003"


class ReservationRequest(BaseModel):
    request_id: str
    requesting_institution_code: str = "999003"
    patient_id: str
    identifier_type: int = 7
    recipient_group: str
    component: str
    quantity: int = Field(gt=0)
    requested_at: datetime | None = None


class ReservationResponse(BaseModel):
    request_id: str
    status: str
    reserved_unit_ids: list[str] = []
    requested_quantity: int
    compatible_available: int
    deficit: int = 0
    reason: str | None = None


class TransfusionRequest(BaseModel):
    reservation_id: int
