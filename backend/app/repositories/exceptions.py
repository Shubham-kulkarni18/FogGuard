"""Exceptions raised by FogGuard read-only dataset repositories (FG-009)."""


class RepositoryError(RuntimeError):
    """Base error for dataset repository failures."""


class DatasetNotFoundError(RepositoryError):
    """Raised when a configured local dataset file does not exist."""


class DatasetMalformedError(RepositoryError):
    """Raised when a dataset file cannot be parsed or violates required schema."""
