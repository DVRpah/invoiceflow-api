from datetime import date, timedelta
from decimal import Decimal

import pytest

from invoiceflow.domain.entities import Invoice, InvoiceLine
from invoiceflow.domain.enums import Currency, InvoiceStatus
from invoiceflow.domain.exceptions import BusinessRuleError


def make_invoice() -> Invoice:
    return Invoice(
        customer_id=__import__("uuid").uuid4(),
        number="INV-2026-000001",
        currency=Currency.MDL,
        due_date=date.today() + timedelta(days=14),
        lines=[
            InvoiceLine(
                description="API integration",
                quantity=Decimal("2"),
                unit_price=Decimal("500.00"),
            )
        ],
    )


def test_invoice_reconciles_partial_and_full_payments() -> None:
    invoice = make_invoice()
    invoice.issue()

    invoice.apply_payment(Decimal("250"))
    assert invoice.status is InvoiceStatus.PARTIALLY_PAID
    assert invoice.balance == Decimal("750.00")

    invoice.apply_payment(Decimal("750"))
    assert invoice.status is InvoiceStatus.PAID
    assert invoice.balance == Decimal("0.00")


def test_invoice_rejects_payment_before_issue() -> None:
    invoice = make_invoice()

    with pytest.raises(BusinessRuleError, match="draft"):
        invoice.apply_payment(Decimal("100"))


def test_invoice_rejects_overpayment() -> None:
    invoice = make_invoice()
    invoice.issue()

    with pytest.raises(BusinessRuleError, match="exceeds"):
        invoice.apply_payment(Decimal("1000.01"))


def test_overdue_status_is_derived_from_due_date() -> None:
    invoice = make_invoice()
    invoice.due_date = date.today() - timedelta(days=1)
    invoice.issue()

    invoice.refresh_overdue_status()

    assert invoice.status is InvoiceStatus.OVERDUE

