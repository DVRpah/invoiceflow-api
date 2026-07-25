from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from invoiceflow.domain.entities import User
from invoiceflow.domain.exceptions import AuthenticationError


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._password_hash = PasswordHash.recommended()

    def hash(self, password: str) -> str:
        return self._password_hash.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        return self._password_hash.verify(password, password_hash)


class JwtTokenService:
    def __init__(self, secret: str, expire_minutes: int) -> None:
        self.secret = secret
        self.expire_minutes = expire_minutes

    def create(self, user: User) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": str(user.id),
            "role": user.role.value,
            "iat": now,
            "exp": now + timedelta(minutes=self.expire_minutes),
        }
        return jwt.encode(payload, self.secret, algorithm="HS256")

    def decode_subject(self, token: str) -> UUID:
        try:
            payload = jwt.decode(token, self.secret, algorithms=["HS256"])
            return UUID(payload["sub"])
        except (InvalidTokenError, KeyError, ValueError) as exc:
            raise AuthenticationError("Invalid or expired access token") from exc

