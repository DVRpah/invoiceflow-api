from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from invoiceflow.domain.enums import Currency, InvoiceStatus, Role


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorResponse(BaseModel):
    detail: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: Role


class UserResponse(ApiModel):
    id: UUID
    email: EmailStr
    role: Role
    is_active: bool
    created_at: datetime


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    tax_id: str | None = Field(default=None, max_length=64)


class CustomerResponse(ApiModel):
    id: UUID
    name: str
    email: EmailStr
    tax_id: str | None
    created_at: datetime


class InvoiceLineCreate(BaseModel):
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class InvoiceCreate(BaseModel):
    customer_id: UUID
    currency: Currency
    due_date: date
    lines: list[InvoiceLineCreate] = Field(min_length=1, max_length=100)


class InvoiceLineResponse(ApiModel):
    id: UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    total: Decimal


class InvoiceResponse(ApiModel):
    id: UUID
    number: str
    customer_id: UUID
    currency: Currency
    due_date: date
    status: InvoiceStatus
    lines: list[InvoiceLineResponse]
    total: Decimal
    paid_amount: Decimal
    balance: Decimal
    issued_at: datetime | None
    created_at: datetime


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: Currency
    reference: str = Field(min_length=1, max_length=200)


class PaymentResponse(ApiModel):
    id: UUID
    invoice_id: UUID
    amount: Decimal
    currency: Currency
    amount_in_invoice_currency: Decimal
    reference: str
    idempotency_key: str
    paid_at: datetime
    created: bool


class RevenueResponse(ApiModel):
    currency: Currency
    invoiced: Decimal
    collected: Decimal
    outstanding: Decimal

