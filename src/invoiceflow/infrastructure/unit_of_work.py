from sqlalchemy.orm import Session

from invoiceflow.infrastructure.repositories import (
    SqlAlchemyCustomerRepository,
    SqlAlchemyInvoiceRepository,
    SqlAlchemyPaymentRepository,
    SqlAlchemyUserRepository,
)


class SqlAlchemyUnitOfWork:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = SqlAlchemyUserRepository(session)
        self.customers = SqlAlchemyCustomerRepository(session)
        self.invoices = SqlAlchemyInvoiceRepository(session)
        self.payments = SqlAlchemyPaymentRepository(session)

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if exc_type:
            self.rollback()

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

