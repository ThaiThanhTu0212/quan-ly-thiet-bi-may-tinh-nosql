"""Internal inventory ledger document; never accept actor/time from client input."""
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MovementType = Literal['opening', 'receipt', 'adjustment', 'sale', 'cancellation']
MAX_QUANTITY = 2**31 - 1


class InventoryMovement(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    movement_id: str = Field(default_factory=lambda: 'IM_' + uuid4().hex, pattern=r'^IM_[a-f0-9]{32}$')
    sku: str = Field(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')
    quantity_delta: int = Field(strict=True, ge=-MAX_QUANTITY, le=MAX_QUANTITY)
    movement_type: MovementType
    actor_id: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    request_id: str = Field(min_length=8, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')
    order_code: str | None = Field(default=None, min_length=1, max_length=100)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator('created_at', mode='before')
    @classmethod
    def utc_datetime(cls, value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('created_at must be a timezone-aware datetime, not an ISO string')
        return value.astimezone(timezone.utc)

    @model_validator(mode='after')
    def valid_business_movement(self):
        if self.quantity_delta == 0:
            raise ValueError('quantity_delta must not be zero')
        if self.movement_type in ('opening', 'receipt', 'cancellation') and self.quantity_delta < 0:
            raise ValueError('opening, receipt and cancellation must increase stock')
        if self.movement_type == 'sale' and self.quantity_delta > 0:
            raise ValueError('sale must decrease stock')
        if self.movement_type in ('sale', 'cancellation'):
            if self.order_code is None:
                raise ValueError('sale and cancellation require order_code')
        elif self.order_code is not None:
            raise ValueError('only sale and cancellation may reference an order')
        return self


class InventoryRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    sku: str = Field(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')
    reason: str = Field(min_length=1, max_length=500)
    request_id: str = Field(min_length=8, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')


class ReceiptRequest(InventoryRequest):
    quantity: int = Field(strict=True, ge=1, le=MAX_QUANTITY)


class AdjustmentRequest(InventoryRequest):
    quantity_delta: int = Field(strict=True, ge=-MAX_QUANTITY, le=MAX_QUANTITY)

    @field_validator('quantity_delta')
    @classmethod
    def nonzero(cls, value):
        if value == 0:
            raise ValueError('quantity_delta must not be zero')
        return value


class InventoryResult(BaseModel):
    movement: InventoryMovement
    current_stock: int | None
    replayed: bool


class InventoryHistory(BaseModel):
    items: list[InventoryMovement]
    total: int


InventoryAuditStatus = Literal['matched', 'mismatch', 'untracked', 'invalid']


class InventoryAuditItem(BaseModel):
    sku: str
    name: str
    baseline_at: datetime | None
    current_stock: int | None
    expected_stock: int | None
    difference: int | None
    status: InventoryAuditStatus


class InventoryAuditResult(BaseModel):
    items: list[InventoryAuditItem]
    total: int
    summary: dict[InventoryAuditStatus, int]
