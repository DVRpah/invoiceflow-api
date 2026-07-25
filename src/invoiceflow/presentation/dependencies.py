from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from invoiceflow.domain.entities import User
from invoiceflow.domain.exceptions import AuthenticationError
from invoiceflow.infrastructure.config import Settings, get_settings
from invoiceflow.infrastructure.database import get_session
from invoiceflow.infrastructure.security import JwtTokenService
from invoiceflow.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: SessionDep,
    settings: SettingsDep,
) -> User:
    tokens = JwtTokenService(settings.jwt_secret, settings.access_token_expire_minutes)
    user_id = tokens.decode_subject(token)
    with SqlAlchemyUnitOfWork(session) as uow:
        user = uow.users.get(user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User is inactive or no longer exists")
        return user


CurrentUser = Annotated[User, Depends(get_current_user)]

