"""Domain errors. Raised in services/repository and mapped to HTTP responses in one place (main.py)."""

from __future__ import annotations


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class DocumentNotFound(AppError):
    status_code = 404
    code = "document_not_found"

    def __init__(self, doc_id: int):
        super().__init__(f"Document {doc_id} does not exist.")


class DuplicateDocument(AppError):
    status_code = 409
    code = "duplicate_document"

    def __init__(self, name: str):
        super().__init__(f"A document named '{name}' already exists.")


class InvalidQuery(AppError):
    status_code = 400
    code = "invalid_query"


class DatabaseUnavailable(AppError):
    status_code = 503
    code = "database_unavailable"

    def __init__(self):
        super().__init__("The database is unavailable. Please try again later.")
