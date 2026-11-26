from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str
    phone: str
    password: str = Field(min_length=8, max_length=128)
    organization_slug: str | None = None


class LoginIn(BaseModel):
    identifier: str
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class RecoveryIn(BaseModel):
    identifier: str


class RecoveryConfirmIn(BaseModel):
    identifier: str
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdate(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    fcm_token: str | None = None


class ClientIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = None
    email: str | None = None
    birth_date: date | None = None
    comments: str | None = None
    preferences: str | None = None


class ClientUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    birth_date: date | None = None
    comments: str | None = None
    preferences: str | None = None


class InteractionIn(BaseModel):
    type: str = Field(min_length=2, max_length=40)
    note: str = Field(min_length=1)


class EmployeeIn(BaseModel):
    full_name: str
    email: str | None = None
    phone: str | None = None
    password: str = Field(min_length=8, max_length=128)
    position: str
    bio: str | None = None
    hire_date: date | None = None
    roles: list[str]


class EmployeeUpdate(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    position: str | None = None
    bio: str | None = None
    hire_date: date | None = None
    roles: list[str] | None = None


class ScheduleDay(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    is_day_off: bool = False


class ServiceIn(BaseModel):
    category_id: uuid.UUID
    name: str
    description: str | None = None
    price: Decimal = Field(ge=0)
    duration_minutes: int = Field(gt=0, le=24 * 60)
    is_active: bool = True


class ServiceUpdate(BaseModel):
    category_id: uuid.UUID | None = None
    name: str | None = None
    description: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    duration_minutes: int | None = Field(default=None, gt=0, le=24 * 60)
    is_active: bool | None = None


class AddonIn(BaseModel):
    name: str
    description: str | None = None
    price: Decimal = Field(ge=0)
    extra_minutes: int = Field(ge=0, le=24 * 60)


class AddonUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    extra_minutes: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class StudioIn(BaseModel):
    name: str
    description: str | None = None
    capacity: int = Field(default=1, ge=1)


class StudioUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    capacity: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class HoursDay(BaseModel):
    weekday: int = Field(ge=0, le=6)
    opens_at: time | None = None
    closes_at: time | None = None
    is_closed: bool = False


class ZoneIn(BaseModel):
    name: str
    description: str | None = None


class HoldIn(BaseModel):
    studio_id: uuid.UUID
    service_id: uuid.UUID
    photographer_id: uuid.UUID | None = None
    starts_at: datetime


class OrderIn(BaseModel):
    client_id: uuid.UUID
    service_id: uuid.UUID
    studio_id: uuid.UUID
    photographer_id: uuid.UUID | None = None
    starts_at: datetime
    addon_ids: list[uuid.UUID] = []
    comment: str | None = None
    bonus_to_spend: Decimal = Decimal("0")
    prepayment_required: Decimal = Decimal("0")
    status: str = "CONFIRMED"


class HoldOrderIn(BaseModel):
    hold_id: uuid.UUID
    addon_ids: list[uuid.UUID] = []
    comment: str | None = None
    bonus_to_spend: Decimal = Decimal("0")


class TransitionIn(BaseModel):
    status: str
    comment: str | None = None


class RescheduleIn(BaseModel):
    starts_at: datetime
    studio_id: uuid.UUID | None = None
    photographer_id: uuid.UUID | None = None


class PaymentIn(BaseModel):
    order_id: uuid.UUID
    amount: Decimal = Field(gt=0)
    method: str
    kind: str
    comment: str | None = None


class ExpenseIn(BaseModel):
    category: str
    amount: Decimal = Field(gt=0)
    description: str
    occurred_on: date


class ExpenseUpdate(BaseModel):
    category: str | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    description: str | None = None
    occurred_on: date | None = None


class GalleryIn(BaseModel):
    order_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)


class PublishIn(BaseModel):
    access_expires_at: datetime | None = None


class RetouchIn(BaseModel):
    order_id: uuid.UUID
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None
    comment: str | None = None


class ReviewIn(BaseModel):
    order_id: uuid.UUID
    rating: int = Field(ge=1, le=5)
    text: str | None = None


class LoyaltyAdjustIn(BaseModel):
    amount: Decimal
    comment: str = Field(min_length=3, max_length=500)


class OrganizationUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    timezone: str | None = None
    description: str | None = None
