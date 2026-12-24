"""
Custom errors and how they are turned into HTTP responses.

Services raise these errors (for example NotFoundError) without knowing
anything about HTTP. One handler converts them into a consistent JSON reply:

    {"detail": "Project 42 not found"}

This keeps business logic separate from the web layer.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base class for all expected application errors."""

    status_code: int = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str) -> None:
        """Store the message that will be sent back to the user."""
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """The requested record does not exist (HTTP 404)."""

    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(AppError):
    """The request clashes with existing data, e.g. a duplicate email (HTTP 409)."""

    status_code = status.HTTP_409_CONFLICT


class PermissionDeniedError(AppError):
    """The user is logged in but not allowed to do this (HTTP 403)."""

    status_code = status.HTTP_403_FORBIDDEN


class AuthenticationError(AppError):
    """The user is not logged in, or the token is invalid (HTTP 401)."""

    status_code = status.HTTP_401_UNAUTHORIZED


class BusinessRuleError(AppError):
    """The input is well-formed but breaks a business rule (HTTP 422)."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


def register_exception_handlers(app: FastAPI) -> None:
    """Attach one handler that converts any AppError into a JSON response."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if isinstance(exc, AuthenticationError) else None
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message}, headers=headers)
