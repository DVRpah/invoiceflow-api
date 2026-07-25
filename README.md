# InvoiceFlow API

InvoiceFlow is a portfolio-ready REST API for invoice management and payment
reconciliation. It targets Moldovan SMEs, supports MDL, EUR, and USD, and demonstrates
business rules, authentication, database migrations, testing, and clean architecture.

## Highlights

- JWT authentication with `admin`, `accountant`, and `client` roles
- Customers, itemized invoices, issuing, filtering, and overdue-state calculation
- Partial and full payment reconciliation
- Idempotency keys that make payment retries safe
- Deterministic multicurrency conversion through a replaceable exchange-rate adapter
- Monthly revenue reports grouped by currency
- PostgreSQL persistence with SQLAlchemy and Alembic migrations
- OpenAPI documentation at `/docs`
- Unit and API integration tests

Redis, Celery, and Docker are intentionally not used.

## Architecture

Dependencies point inward. The domain layer has no FastAPI, SQLAlchemy, or Pydantic imports.

```text
src/invoiceflow/
├── domain/          entities, enums, business rules, domain errors
├── application/     use cases and abstract ports
├── infrastructure/  SQLAlchemy, PostgreSQL, JWT, Argon2, exchange rates
└── presentation/    FastAPI routes, dependencies, request/response schemas
```

The `UnitOfWork`, repository, token, password, and exchange-rate interfaces allow outer
adapters to be replaced without changing business rules.

## Requirements

- Python 3.12 or newer
- PostgreSQL 15 or newer

The versions in `pyproject.toml` are pinned to current stable releases as of
25 July 2026.

## Run locally

Create a database and user in PostgreSQL, then:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

python -m pip install -e ".[dev]"
copy .env.example .env
```

Edit `.env`, especially `DATABASE_URL`, `JWT_SECRET`, and the bootstrap credentials.
Then initialize and start the service:

```bash
alembic upgrade head
python -m invoiceflow.scripts.bootstrap_admin
fastapi dev src/invoiceflow/main.py
```

Open <http://127.0.0.1:8000/docs>. Use the **Authorize** button with the bootstrap
administrator email and password.

## Typical workflow

1. `POST /api/v1/auth/token`
2. `POST /api/v1/customers`
3. `POST /api/v1/invoices`
4. `POST /api/v1/invoices/{id}/issue`
5. `POST /api/v1/invoices/{id}/payments` with an `Idempotency-Key` header
6. `GET /api/v1/reports/monthly-revenue`

Payment requests repeated with the same idempotency key return the original payment with
HTTP 200 instead of charging twice.

## Tests and quality checks

```bash
ruff check .
pytest
```

The API tests run against an isolated in-memory SQLite database; production uses
PostgreSQL through the same repository adapter.

## Production notes

- Replace `FixedExchangeRateProvider` with a bank or National Bank adapter.
- Store the JWT secret in a secrets manager and rotate it regularly.
- Run Alembic migrations as a deployment step.
- Invoice number generation is suitable for this demo. A production system should use a
  database sequence or locked counter to guarantee numbering under heavy concurrency.

