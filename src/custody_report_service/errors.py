class InvalidHoldingError(ValueError):
    pass


class NotFoundError(Exception):
    """A requested resource does not exist. Mapped to HTTP 404."""

    code = "not_found"


class HoldingNotFoundError(NotFoundError):
    code = "holding_not_found"


class UnsupportedFileError(Exception):
    """The uploaded file is not a type we accept. Mapped to HTTP 415."""

    code = "unsupported_file_type"


class UnknownCustodianError(Exception):
    code = "unknown_custodian"


class InvalidFileFormatError(Exception):
    code = "invalid_file_format"


class DocumentConflictError(Exception):
    code = "document_conflict"


class AuthenticationError(Exception):
    """Missing, malformed, unknown or revoked API key. Mapped to HTTP 401."""

    code = "invalid_api_key"


class PermissionDeniedError(Exception):
    """Valid key without the required scope. Mapped to HTTP 403."""

    code = "insufficient_scope"


class JobNotFoundError(NotFoundError):
    code = "job_not_found"


class ReviewItemNotFoundError(NotFoundError):
    code = "review_item_not_found"


class InvalidReviewError(Exception):
    """The corrected rows still fail validation. Mapped to HTTP 422."""

    code = "invalid_review"


class IdempotencyKeyMismatchError(Exception):
    """The Idempotency-Key was already used for a different request. Mapped to 422."""

    code = "idempotency_key_mismatch"


class IdempotencyKeyInUseError(Exception):
    """A request with this Idempotency-Key is still being processed. Mapped to 409."""

    code = "idempotency_key_in_use"


class RateLimitedError(Exception):
    """The API key sent too many requests. Mapped to HTTP 429."""

    code = "rate_limited"

    def __init__(self, retry_after: int):
        super().__init__("Too many requests")
        self.retry_after = retry_after
