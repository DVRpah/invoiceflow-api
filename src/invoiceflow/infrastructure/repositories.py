from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from invoiceflow.domain.entities import Customer, Invoice, InvoiceLine, Payment, User
from invoiceflow.domain.enums import Currency, InvoiceStatus, Role
from invoiceflow.infrastructure.models import (
    CustomerModel,
    InvoiceLineModel,
    InvoiceModel,
    PaymentModel,
    UserModel,
)


def user_to_entity(row: UserModel) -> User:
    return User(
        id=row.id,
        email=row.email,
        password_hash=row.password_hash,
        role=Role(row.role),
        is_active=row.is_active,
        created_at=row.created_at,
    )


def customer_to_entity(row: CustomerModel) -> Customer:
    return Customer(
        id=row.id,
        name=row.name,
        email=row.email,
        tax_id=row.tax_id,
        created_at=row.created_at,
    )


def invoice_to_entity(row: InvoiceModel) -> Invoice:
    return Invoice(
        id=row.id,
        number=row.number,
        customer_id=row.customer_id,
        currency=Currency(row.currency),
        due_date=row.due_date,
        status=InvoiceStatus(row.status),
        paid_amount=row.paid_amount,
        issued_at=row.issued_at,
        created_at=row.created_at,
        lines=[
            InvoiceLine(
                id=line.id,
                description=line.description,
                quantity=line.quantity,
                unit_price=line.unit_price,
            )
            for line in row.lines
        ],
    )


def payment_to_entity(row: PaymentModel) -> Payment:
    return Payment(
        id=row.id,
        invoice_id=row.invoice_id,
        amount=row.amount,
        currency=Currency(row.currency),
        amount_in_invoice_currency=row.amount_in_invoice_currency,
        reference=row.reference,
        idempotency_key=row.idempotency_key,
        paid_at=row.paid_at,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, user: User) -> None:
        self.session.add(
            UserModel(
                id=user.id,
                email=user.email,
                password_hash=user.password_hash,
                role=user.role.value,
                is_active=user.is_active,
                created_at=user.created_at,
            )
        )

    def get(self, user_id: UUID) -> User | None:
        row = self.session.get(UserModel, user_id)
        return user_to_entity(row) if row else None

    def get_by_email(self, email: str) -> User | None:
        row = self.session.scalar(select(UserModel).where(UserModel.email == email))
        return user_to_entity(row) if row else None


class SqlAlchemyCustomerRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, customer: Customer) -> None:
        self.session.add(
            CustomerModel(
                id=customer.id,
                name=customer.name,
                email=customer.email,
                tax_id=customer.tax_id,
                created_at=customer.created_at,
            )
        )

    def get(self, customer_id: UUID) -> Customer | None:
        row = self.session.get(CustomerModel, customer_id)
        return customer_to_entity(row) if row else None

    def get_by_email(self, email: str) -> Customer | None:
        row = self.session.scalar(
            select(CustomerModel).where(CustomerModel.email == email)
        )
        return customer_to_entity(row) if row else None

    def list(self, *, offset: int, limit: int) -> Sequence[Customer]:
        rows = self.session.scalars(
            select(CustomerModel)
            .order_by(CustomerModel.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return [customer_to_entity(row) for row in rows]


class SqlAlchemyInvoiceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _query(self):
        return select(InvoiceModel).options(selectinload(InvoiceModel.lines))

    def add(self, invoice: Invoice) -> None:
        self.session.add(
            InvoiceModel(
                id=invoice.id,
                number=invoice.number,
                customer_id=invoice.customer_id,
                currency=invoice.currency.value,
                due_date=invoice.due_date,
                status=invoice.status.value,
                paid_amount=invoice.paid_amount,
                issued_at=invoice.issued_at,
                created_at=invoice.created_at,
                lines=[
                    InvoiceLineModel(
                        id=line.id,
                        description=line.description,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                    )
                    for line in invoice.lines
                ],
            )
        )

    def save(self, invoice: Invoice) -> None:
        row = self.session.get(InvoiceModel, invoice.id)
        if row is None:
            self.add(invoice)
            return
        row.status = invoice.status.value
        row.paid_amount = invoice.paid_amount
        row.issued_at = invoice.issued_at
        row.due_date = invoice.due_date

    def get(self, invoice_id: UUID) -> Invoice | None:
        row = self.session.scalar(self._query().where(InvoiceModel.id == invoice_id))
        return invoice_to_entity(row) if row else None

    def get_by_number(self, number: str) -> Invoice | None:
        row = self.session.scalar(self._query().where(InvoiceModel.number == number))
        return invoice_to_entity(row) if row else None

    def list(
        self,
        *,
        status: InvoiceStatus | None,
        customer_id: UUID | None,
        offset: int,
        limit: int,
    ) -> Sequence[Invoice]:
        query = self._query()
        if status:
            query = query.where(InvoiceModel.status == status.value)
        if customer_id:
            query = query.where(InvoiceModel.customer_id == customer_id)
        rows = self.session.scalars(
            query.order_by(InvoiceModel.created_at.desc()).offset(offset).limit(limit)
        )
        return [invoice_to_entity(row) for row in rows]

    def next_number(self) -> str:
        year = datetime.now(UTC).year
        count = self.session.scalar(
            select(func.count()).select_from(InvoiceModel).where(
                InvoiceModel.number.like(f"INV-{year}-%")
            )
        )
        return f"INV-{year}-{(count or 0) + 1:06d}"


class SqlAlchemyPaymentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, payment: Payment) -> None:
        self.session.add(
            PaymentModel(
                id=payment.id,
                invoice_id=payment.invoice_id,
                amount=payment.amount,
                currency=payment.currency.value,
                amount_in_invoice_currency=payment.amount_in_invoice_currency,
                reference=payment.reference,
                idempotency_key=payment.idempotency_key,
                paid_at=payment.paid_at,
            )
        )

    def get_by_idempotency_key(self, key: str) -> Payment | None:
        row = self.session.scalar(
            select(PaymentModel).where(PaymentModel.idempotency_key == key)
        )
        return payment_to_entity(row) if row else None

