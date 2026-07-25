from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from invoiceflow.application.use_cases import (
    Authenticate,
    CreateCustomer,
    CreateInvoice,
    CreateUser,
    GetInvoice,
    InvoiceLineInput,
    IssueInvoice,
    ListCustomers,
    ListInvoices,
    MonthlyRevenue,
    RecordPayment,
)
from invoiceflow.domain.enums import Currency, InvoiceStatus
from invoiceflow.infrastructure.exchange_rates import FixedExchangeRateProvider
from invoiceflow.infrastructure.security import Argon2PasswordHasher, JwtTokenService
from invoiceflow.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from invoiceflow.presentation.dependencies import CurrentUser, SessionDep, SettingsDep
from invoiceflow.presentation.schemas import (
    CustomerCreate,
    CustomerResponse,
    InvoiceCreate,
    InvoiceResponse,
    PaymentCreate,
    PaymentResponse,
    RevenueResponse,
    TokenResponse,
    UserCreate,
    UserResponse,
)

router = APIRouter(prefix="/api/v1")


@router.post("/auth/token", response_model=TokenResponse, tags=["Authentication"])
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    token = Authenticate(
        SqlAlchemyUnitOfWork(session),
        Argon2PasswordHasher(),
        JwtTokenService(settings.jwt_secret, settings.access_token_expire_minutes),
    ).execute(form.username, form.password)
    return TokenResponse(access_token=token)


@router.get("/users/me", response_model=UserResponse, tags=["Users"])
def me(actor: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(actor)


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Users"],
)
def create_user(
    payload: UserCreate, actor: CurrentUser, session: SessionDep
) -> UserResponse:
    user = CreateUser(SqlAlchemyUnitOfWork(session), Argon2PasswordHasher()).execute(
        actor, payload.email, payload.password, payload.role
    )
    return UserResponse.model_validate(user)


@router.post(
    "/customers",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Customers"],
)
def create_customer(
    payload: CustomerCreate, actor: CurrentUser, session: SessionDep
) -> CustomerResponse:
    customer = CreateCustomer(SqlAlchemyUnitOfWork(session)).execute(
        actor, payload.name, payload.email, payload.tax_id
    )
    return CustomerResponse.model_validate(customer)


@router.get("/customers", response_model=list[CustomerResponse], tags=["Customers"])
def list_customers(
    actor: CurrentUser,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[CustomerResponse]:
    customers = ListCustomers(SqlAlchemyUnitOfWork(session)).execute(actor, offset, limit)
    return [CustomerResponse.model_validate(customer) for customer in customers]


@router.post(
    "/invoices",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Invoices"],
)
def create_invoice(
    payload: InvoiceCreate, actor: CurrentUser, session: SessionDep
) -> InvoiceResponse:
    invoice = CreateInvoice(SqlAlchemyUnitOfWork(session)).execute(
        actor=actor,
        customer_id=payload.customer_id,
        currency=payload.currency,
        due_date=payload.due_date,
        lines=[
            InvoiceLineInput(line.description, line.quantity, line.unit_price)
            for line in payload.lines
        ],
    )
    return InvoiceResponse.model_validate(invoice)


@router.post(
    "/invoices/{invoice_id}/issue",
    response_model=InvoiceResponse,
    tags=["Invoices"],
)
def issue_invoice(
    invoice_id: UUID, actor: CurrentUser, session: SessionDep
) -> InvoiceResponse:
    invoice = IssueInvoice(SqlAlchemyUnitOfWork(session)).execute(actor, invoice_id)
    return InvoiceResponse.model_validate(invoice)


@router.get(
    "/invoices/{invoice_id}", response_model=InvoiceResponse, tags=["Invoices"]
)
def get_invoice(
    invoice_id: UUID, actor: CurrentUser, session: SessionDep
) -> InvoiceResponse:
    invoice = GetInvoice(SqlAlchemyUnitOfWork(session)).execute(actor, invoice_id)
    return InvoiceResponse.model_validate(invoice)


@router.get("/invoices", response_model=list[InvoiceResponse], tags=["Invoices"])
def list_invoices(
    actor: CurrentUser,
    session: SessionDep,
    invoice_status: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
    customer_id: UUID | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[InvoiceResponse]:
    invoices = ListInvoices(SqlAlchemyUnitOfWork(session)).execute(
        actor, invoice_status, customer_id, offset, limit
    )
    return [InvoiceResponse.model_validate(invoice) for invoice in invoices]


@router.post(
    "/invoices/{invoice_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Payments"],
)
def record_payment(
    invoice_id: UUID,
    payload: PaymentCreate,
    actor: CurrentUser,
    session: SessionDep,
    response: Response,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=8, max_length=128)
    ],
) -> PaymentResponse:
    payment, created = RecordPayment(
        SqlAlchemyUnitOfWork(session), FixedExchangeRateProvider()
    ).execute(
        actor,
        invoice_id,
        payload.amount,
        payload.currency,
        payload.reference,
        idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return PaymentResponse(
        id=payment.id,
        invoice_id=payment.invoice_id,
        amount=payment.amount,
        currency=payment.currency,
        amount_in_invoice_currency=payment.amount_in_invoice_currency,
        reference=payment.reference,
        idempotency_key=payment.idempotency_key,
        paid_at=payment.paid_at,
        created=created,
    )


@router.get("/reports/monthly-revenue", response_model=RevenueResponse, tags=["Reports"])
def monthly_revenue(
    actor: CurrentUser,
    session: SessionDep,
    year: Annotated[int, Query(ge=2000, le=2100)] = datetime.now().year,
    month: Annotated[int, Query(ge=1, le=12)] = datetime.now().month,
    currency: Currency = Currency.MDL,
) -> RevenueResponse:
    report = MonthlyRevenue(SqlAlchemyUnitOfWork(session)).execute(
        actor, year, month, currency
    )
    return RevenueResponse.model_validate(report)
