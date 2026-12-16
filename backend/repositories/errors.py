"""Repository-level errors."""


class NotFoundError(LookupError):
    """Raised when a requested record does not exist."""


class StatusConflictError(RuntimeError):
    """Raised when a task status update loses an optimistic-concurrency race."""