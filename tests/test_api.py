from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from invoiceflow.domain.entities import User
from invoiceflow.domain.enums import Role
from invoiceflow.infrastructure.database import Base, get_session
from invoiceflow.infrastructure.security import Argon2PasswordHasher
from invoiceflow.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from invoiceflow.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_sessions = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)

    with test_sessions() as session, SqlAlchemyUnitOfWork(session) as uow:
        uow.users.add(
            User(
                email="admin@example.com",
                password_hash=Argon2PasswordHasher().hash("StrongPass123!"),
                role=Role.ADMIN,
            )
        )
        uow.commit()

    def override_session() -> Iterator[Session]:
        with test_sessions() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(engine)


def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/token",
        data={"username": "admin@example.com", "password": "StrongPass123!"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_full_invoice_payment_workflow_and_idempotency(client: TestClient) -> None:
    headers = auth_headers(client)
    customer_response = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Acme SRL", "email": "office@acme.md", "tax_id": "1003600000000"},
    )
    assert customer_response.status_code == 201

    invoice_response = client.post(
        "/api/v1/invoices",
        headers=headers,
        json={
            "customer_id": customer_response.json()["id"],
            "currency": "MDL",
            "due_date": "2026-08-31",
            "lines": [
                {
                    "description": "Backend development",
                    "quantity": "2",
                    "unit_price": "500.00",
                }
            ],
        },
    )
    assert invoice_response.status_code == 201
    invoice_id = invoice_response.json()["id"]
    assert invoice_response.json()["total"] == "1000.00"

    issued = client.post(f"/api/v1/invoices/{invoice_id}/issue", headers=headers)
    assert issued.status_code == 200
    assert issued.json()["status"] == "issued"

    payment_headers = {**headers, "Idempotency-Key": "bank-event-0001"}
    payment = client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers=payment_headers,
        json={"amount": "1000.00", "currency": "MDL", "reference": "MAIB-123"},
    )
    assert payment.status_code == 201
    assert payment.json()["created"] is True

    replay = client.post(
        f"/api/v1/invoices/{invoice_id}/payments",
        headers=payment_headers,
        json={"amount": "1000.00", "currency": "MDL", "reference": "MAIB-123"},
    )
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["id"] == payment.json()["id"]

    invoice = client.get(f"/api/v1/invoices/{invoice_id}", headers=headers)
    assert invoice.json()["status"] == "paid"
    assert invoice.json()["balance"] == "0.00"


def test_protected_endpoint_requires_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/customers")

    assert response.status_code == 401


def test_health_check(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}

