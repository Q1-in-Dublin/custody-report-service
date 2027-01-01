import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from custody_report_service.errors import (
    AuthenticationError,
    DocumentConflictError,
    IdempotencyKeyInUseError,
    IdempotencyKeyMismatchError,
    InvalidFileFormatError,
    InvalidReviewError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    UnknownCustodianError,
    UnsupportedFileError,
)
from custody_report_service.routers import documents, holdings, jobs, reviews
from custody_report_service.storage import ensure_bucket

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_bucket()
    yield


app = FastAPI(title="custody-report-service", lifespan=lifespan)
app.include_router(holdings.router)
app.include_router(documents.router)
app.include_router(jobs.router)
app.include_router(reviews.router)


def error_body(code: str, message: str, details: list | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or []}}


@app.exception_handler(NotFoundError)
async def handle_not_found(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body(exc.code, str(exc)))


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=error_body(
            "validation_error",
            "Request validation failed",
            jsonable_encoder(exc.errors()),
        ),
    )


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=error_body("internal_error", "Internal server error"),
    )


@app.exception_handler(UnsupportedFileError)
async def handle_unsupported_file(
    request: Request, exc: UnsupportedFileError
) -> JSONResponse:
    return JSONResponse(status_code=415, content=error_body(exc.code, str(exc)))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.exception_handler(UnknownCustodianError)
def unknown_custodian_handler(request: Request, exc: UnknownCustodianError):
    return JSONResponse(status_code=422, content=error_body(exc.code, str(exc)))


@app.exception_handler(InvalidFileFormatError)
def invalid_file_format_handler(request: Request, exc: InvalidFileFormatError):
    return JSONResponse(
        status_code=422,
        content=error_body(exc.code, str(exc)),
    )


@app.exception_handler(InvalidReviewError)
def invalid_review_handler(request: Request, exc: InvalidReviewError):
    return JSONResponse(status_code=422, content=error_body(exc.code, str(exc)))


@app.exception_handler(DocumentConflictError)
def document_conflict_handler(request: Request, exc: DocumentConflictError):
    return JSONResponse(
        status_code=409,
        content=error_body(exc.code, str(exc)),
    )


@app.exception_handler(AuthenticationError)
def authentication_error_handler(request: Request, exc: AuthenticationError):
    return JSONResponse(
        status_code=401,
        content=error_body(exc.code, str(exc)),
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.exception_handler(PermissionDeniedError)
def permission_denied_handler(request: Request, exc: PermissionDeniedError):
    return JSONResponse(status_code=403, content=error_body(exc.code, str(exc)))


@app.exception_handler(IdempotencyKeyMismatchError)
def idempotency_key_mismatch_handler(
    request: Request, exc: IdempotencyKeyMismatchError
):
    return JSONResponse(status_code=422, content=error_body(exc.code, str(exc)))


@app.exception_handler(IdempotencyKeyInUseError)
def idempotency_key_in_use_handler(request: Request, exc: IdempotencyKeyInUseError):
    return JSONResponse(status_code=409, content=error_body(exc.code, str(exc)))


@app.exception_handler(RateLimitedError)
def rate_limited_handler(request: Request, exc: RateLimitedError):
    return JSONResponse(
        status_code=429,
        content=error_body(exc.code, str(exc)),
        headers={"Retry-After": str(exc.retry_after)},
    )
