from invoiceflow.domain.entities import User
from invoiceflow.domain.enums import Role
from invoiceflow.infrastructure.config import get_settings
from invoiceflow.infrastructure.database import SessionFactory
from invoiceflow.infrastructure.security import Argon2PasswordHasher
from invoiceflow.infrastructure.unit_of_work import SqlAlchemyUnitOfWork


def main() -> None:
    settings = get_settings()
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        raise SystemExit(
            "Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD before running this command."
        )
    with SessionFactory() as session, SqlAlchemyUnitOfWork(session) as uow:
        email = settings.bootstrap_admin_email.lower()
        if uow.users.get_by_email(email):
            print(f"Admin already exists: {email}")
            return
        uow.users.add(
            User(
                email=email,
                password_hash=Argon2PasswordHasher().hash(
                    settings.bootstrap_admin_password
                ),
                role=Role.ADMIN,
            )
        )
        uow.commit()
        print(f"Created admin: {email}")


if __name__ == "__main__":
    main()

