from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from invoiceflow.domain.enums import Currency, InvoiceStatus, Role
from invoiceflow.domain.exceptions import BusinessRuleError

CENT = Decimal("0.01")


def money(value: Decimal | str | int) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(slots=True)
class User:
    email: str
    password_hash: str
    role: Role
    id: UUID = field(default_factory=uuid4)
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(slots=True)
class Customer:
    name: str
    email: str
    tax_id: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(slots=True)
class InvoiceLine:
    description: str
    quantity: Decimal
    unit_price: Decimal
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.quantity = Decimal(self.quantity)
        self.unit_price = money(self.unit_price)
        if self.quantity <= 0:
            raise BusinessRuleError("Line quantity must be greater than zero")
        if self.unit_price < 0:
            raise BusinessRuleError("Line unit price cannot be negative")

    @property
    def total(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass(slots=True)
class Payment:
    invoice_id: UUID
    amount: Decimal
    currency: Currency
    reference: str
    idempotency_key: str
    id: UUID = field(default_factory=uuid4)
    amount_in_invoice_currency: Decimal | None = None
    paid_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.amount = money(self.amount)
        if self.amount <= 0:
            raise BusinessRuleError("Payment amount must be greater than zero")


@dataclass(slots=True)
class Invoice:
    customer_id: UUID
    currency: Currency
    due_date: date
    lines: list[InvoiceLine]
    number: str
    id: UUID = field(default_factory=uuid4)
    status: InvoiceStatus = InvoiceStatus.DRAFT
    paid_amount: Decimal = field(default_factory=lambda: money(0))
    issued_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.lines:
            raise BusinessRuleError("An invoice requires at least one line")
        self.paid_amount = money(self.paid_amount)

    @property
    def total(self) -> Decimal:
        return money(sum((line.total for line in self.lines), Decimal(0)))

    @property
    def balance(self) -> Decimal:
        return money(max(self.total - self.paid_amount, Decimal(0)))

    def issue(self, issued_at: datetime | None = None) -> None:
        if self.status is not InvoiceStatus.DRAFT:
            raise BusinessRuleError("Only draft invoices can be issued")
        self.status = InvoiceStatus.ISSUED
        self.issued_at = issued_at or datetime.now(UTC)

    def apply_payment(self, amount: Decimal) -> None:
        if self.status is InvoiceStatus.DRAFT:
            raise BusinessRuleError("A draft invoice cannot receive payments")
        amount = money(amount)
        if amount > self.balance:
            raise BusinessRuleError("Payment exceeds the outstanding invoice balance")
        self.paid_amount = money(self.paid_amount + amount)
        self.status = (
            InvoiceStatus.PAID
            if self.paid_amount == self.total
            else InvoiceStatus.PARTIALLY_PAID
        )

    def refresh_overdue_status(self, today: date | None = None) -> None:
        today = today or date.today()
        if (
            self.due_date < today
            and self.balance > 0
            and self.status in {InvoiceStatus.ISSUED, InvoiceStatus.PARTIALLY_PAID}
        ):
            self.status = InvoiceStatus.OVERDUE
