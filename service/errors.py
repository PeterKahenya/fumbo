"""One shape for every error: a code for the web to act on, and a message for people."""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

_LOCATIONS = ("body", "query", "path", "header", "cookie")


class ApiError(Exception):
    """An expected refusal.

    Args:
        status: The HTTP status.
        code: A short, stable name for the problem, such as `email_taken`.
        message: What is wrong and what to do about it, in plain words. It's shown as is.
        fields: For a form, what to fix in each field.
        headers: Extra response headers.
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        fields: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        """Keep what the response needs."""
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields
        self.headers = headers


def not_found(what: str) -> ApiError:
    """Build the 404 for something that doesn't exist, or that the caller may not know exists."""
    return ApiError(404, "not_found", f"{what} doesn't exist.")


def invalid(fields: Mapping[str, str]) -> ApiError:
    """Build the 422 for a form, saying what to fix in each field."""
    return ApiError(422, "invalid", "Some of what you entered needs fixing.", fields=fields)


def _respond(error: ApiError) -> JSONResponse:
    content: dict[str, object] = {"code": error.code, "message": error.message}
    if error.fields is not None:
        content["fields"] = dict(error.fields)
    return JSONResponse(content, error.status, headers=error.headers)


def add_error_handlers(app: FastAPI) -> None:
    """Have every error answer in JSON with a `code` and a plain `message`."""

    @app.exception_handler(ApiError)
    async def _expected(_: Request, error: ApiError) -> JSONResponse:
        return _respond(error)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, error: HTTPException) -> JSONResponse:
        status = HTTPStatus(error.status_code)
        message = (
            "There's nothing at this address."
            if status is HTTPStatus.NOT_FOUND
            else f"{status.phrase}."
        )
        code = status.name.lower()
        return JSONResponse({"code": code, "message": message}, status, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = {}
        for problem in error.errors():
            location = [str(part) for part in problem["loc"] if part not in _LOCATIONS]
            # Pydantic puts this in front of the messages of our own validators.
            fields[".".join(location)] = problem["msg"].removeprefix("Value error, ")
        return _respond(invalid(fields))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception) -> JSONResponse:
        # Starlette raises the exception again after answering, so the server logs it.
        return JSONResponse(
            {"code": "unexpected", "message": "Something went wrong in Fumbo. Try again shortly."},
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
