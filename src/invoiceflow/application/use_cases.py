from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from invoiceflow.application.ports import (
    ExchangeRateProvider,
    PasswordHasher,
    TokenService,
    UnitOfWork,
)
from invoiceflow.domain.entities import Customer, Invoice, InvoiceLine, Payment, User, money
from invoiceflow.domain.enums import Currency, InvoiceStatus, Role
from invoiceflow.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
)

STAFF_ROLES = {Role.ADMIN, Role.ACCOUNTANT}


def require_roles(actor: User, allowed: set[Role]) -> None:
    if not actor.is_active:
        raise AuthorizationError("Inactive users cannot perform this action")
    if actor.role not in allowed:
        raise AuthorizationError("You do not have permission to perform this action")


@dataclass(frozen=True, slots=True)
class InvoiceLineInput:
    description: str
    quantity: Decimal
    unit_price: Decimal


class Authenticate:
    def __init__(
        self, uow: UnitOfWork, hasher: PasswordHasher, tokens: TokenService
    ) -> None:
        self.uow = uow
        self.hasher = hasher
        self.tokens = tokens

    def execute(self, email: str, password: str) -> str:
        with self.uow:
            user = self.uow.users.get_by_email(email.lower())
            if (
                user is None
                or not user.is_active
                or not self.hasher.verify(password, user.password_hash)
            ):
                raise AuthenticationError("Incorrect email or password")
            return self.tokens.create(user)


class CreateUser:
    def __init__(self, uow: UnitOfWork, hasher: PasswordHasher) -> None:
        self.uow = uow
        self.hasher = hasher

    def execute(self, actor: User, email: str, password: str, role: Role) -> User:
        require_roles(actor, {Role.ADMIN})
        with self.uow:
            normalized_email = email.strip().lower()
            if self.uow.users.get_by_email(normalized_email):
                raise ConflictError("A user with this email already exists")
            user = User(
                email=normalized_email,
                password_hash=self.hasher.hash(password),
                role=role,
            )
            self.uow.users.add(user)
            self.uow.commit()
            return user


class CreateCustomer:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(
        self, actor: User, name: str, email: str, tax_id: str | None
    ) -> Customer:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            normalized_email = email.strip().lower()
            if self.uow.customers.get_by_email(normalized_email):
                raise ConflictError("A customer with this email already exists")
            customer = Customer(name=name.strip(), email=normalized_email, tax_id=tax_id)
            self.uow.customers.add(customer)
            self.uow.commit()
            return customer


class ListCustomers:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(self, actor: User, offset: int, limit: int) -> list[Customer]:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            return list(self.uow.customers.list(offset=offset, limit=limit))


class CreateInvoice:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(
        self,
        actor: User,
        customer_id: UUID,
        currency: Currency,
        due_date: date,
        lines: list[InvoiceLineInput],
    ) -> Invoice:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            if self.uow.customers.get(customer_id) is None:
                raise NotFoundError("Customer not found")
            invoice = Invoice(
                customer_id=customer_id,
                currency=currency,
                due_date=due_date,
                number=self.uow.invoices.next_number(),
                lines=[
                    InvoiceLine(
                        description=line.description.strip(),
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                    )
                    for line in lines
                ],
            )
            self.uow.invoices.add(invoice)
            self.uow.commit()
            return invoice


class IssueInvoice:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(self, actor: User, invoice_id: UUID) -> Invoice:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            invoice = self.uow.invoices.get(invoice_id)
            if invoice is None:
                raise NotFoundError("Invoice not found")
            invoice.issue()
            self.uow.invoices.save(invoice)
            self.uow.commit()
            return invoice


class GetInvoice:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(self, actor: User, invoice_id: UUID) -> Invoice:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            invoice = self.uow.invoices.get(invoice_id)
            if invoice is None:
                raise NotFoundError("Invoice not found")
            invoice.refresh_overdue_status()
            self.uow.invoices.save(invoice)
            self.uow.commit()
            return invoice


class ListInvoices:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(
        self,
        actor: User,
        status: InvoiceStatus | None,
        customer_id: UUID | None,
        offset: int,
        limit: int,
    ) -> list[Invoice]:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            invoices = list(
                self.uow.invoices.list(
                    status=status,
                    customer_id=customer_id,
                    offset=offset,
                    limit=limit,
                )
            )
            for invoice in invoices:
                invoice.refresh_overdue_status()
                self.uow.invoices.save(invoice)
            self.uow.commit()
            return invoices


class RecordPayment:
    def __init__(self, uow: UnitOfWork, exchange_rates: ExchangeRateProvider) -> None:
        self.uow = uow
        self.exchange_rates = exchange_rates

    def execute(
        self,
        actor: User,
        invoice_id: UUID,
        amount: Decimal,
        currency: Currency,
        reference: str,
        idempotency_key: str,
    ) -> tuple[Payment, bool]:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            existing = self.uow.payments.get_by_idempotency_key(idempotency_key)
            if existing:
                if existing.invoice_id != invoice_id:
                    raise ConflictError("Idempotency key belongs to another invoice")
                return existing, False
            invoice = self.uow.invoices.get(invoice_id)
            if invoice is None:
                raise NotFoundError("Invoice not found")
            converted_amount = self.exchange_rates.convert(amount, currency, invoice.currency)
            invoice.apply_payment(converted_amount)
            self.uow.invoices.save(invoice)
            payment = Payment(
                invoice_id=invoice_id,
                amount=amount,
                currency=currency,
                reference=reference.strip(),
                idempotency_key=idempotency_key,
                amount_in_invoice_currency=money(converted_amount),
            )
            self.uow.payments.add(payment)
            self.uow.commit()
            return payment, True


@dataclass(frozen=True, slots=True)
class RevenueReport:
    currency: Currency
    invoiced: Decimal
    collected: Decimal
    outstanding: Decimal


class MonthlyRevenue:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def execute(self, actor: User, year: int, month: int, currency: Currency) -> RevenueReport:
        require_roles(actor, STAFF_ROLES)
        with self.uow:
            invoices = self.uow.invoices.list(
                status=None, customer_id=None, offset=0, limit=10_000
            )
            selected = [
                invoice
                for invoice in invoices
                if invoice.currency is currency
                and invoice.created_at.year == year
                and invoice.created_at.month == month
            ]
            invoiced = money(sum((invoice.total for invoice in selected), Decimal(0)))
            collected = money(
                sum((invoice.paid_amount for invoice in selected), Decimal(0))
            )
            return RevenueReport(
                currency=currency,
                invoiced=invoiced,
                collected=collected,
                outstanding=money(invoiced - collected),
            )
