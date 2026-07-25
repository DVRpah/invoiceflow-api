from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from invoiceflow.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessRuleError,
    ConflictError,
    NotFoundError,
)
from invoiceflow.infrastructure.config import get_settings
from invoiceflow.presentation.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        summary="Invoice and payment reconciliation for Moldovan SMEs",
        lifespan=lifespan,
    )
    app.include_router(router)

    exception_statuses = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ConflictError: status.HTTP_409_CONFLICT,
        BusinessRuleError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        AuthenticationError: status.HTTP_401_UNAUTHORIZED,
        AuthorizationError: status.HTTP_403_FORBIDDEN,
    }

    for exception_type, status_code in exception_statuses.items():
        def handler(
            request: Request,
            exc: Exception,
            *,
            response_status: int = status_code,
        ) -> JSONResponse:
            headers = (
                {"WWW-Authenticate": "Bearer"}
                if response_status == status.HTTP_401_UNAUTHORIZED
                else None
            )
            return JSONResponse(
                status_code=response_status,
                content={"detail": str(exc)},
                headers=headers,
            )

        app.add_exception_handler(exception_type, handler)

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()

