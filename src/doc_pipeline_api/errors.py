class InvalidHoldingError(ValueError):
    pass


class NotFoundError(Exception):
    """A requested resource does not exist. Mapped to HTTP 404."""

    code = "not_found"


class HoldingNotFoundError(NotFoundError):
    code = "holding_not_found"
