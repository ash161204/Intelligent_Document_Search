"""Domain errors. Raised anywhere below the routers and mapped to HTTP responses in one place (main.py)."""

from __future__ import annotations


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotLoggedIn(AppError):
    status_code = 401
    code = "not_logged_in"

    def __init__(self):
        super().__init__("Please log in.")


class WrongLogin(AppError):
    status_code = 401
    code = "wrong_login"

    def __init__(self):
        super().__init__("Wrong email or password.")


class TooManyAttempts(AppError):
    status_code = 429
    code = "too_many_attempts"

    def __init__(self, message: str = "Too many failed logins. Please wait 15 minutes and try again."):
        super().__init__(message)


class EmailTaken(AppError):
    status_code = 409
    code = "email_taken"

    def __init__(self):
        super().__init__("An account with this email already exists. Try logging in.")


class ManualNotFound(AppError):
    """Also used for somebody else's manual, so ids can't be probed."""

    status_code = 404
    code = "manual_not_found"

    def __init__(self):
        super().__init__("This manual doesn't exist.")


class PageNotFound(AppError):
    status_code = 404
    code = "page_not_found"

    def __init__(self):
        super().__init__("This page doesn't exist.")


class DuplicateManual(AppError):
    status_code = 409
    code = "duplicate_manual"

    def __init__(self):
        super().__init__("You have already added this file.")


class ManualNotReady(AppError):
    status_code = 409
    code = "manual_not_ready"

    def __init__(self):
        super().__init__("This manual isn't ready to search yet.")


class TooManyManuals(AppError):
    status_code = 409
    code = "too_many_manuals"


class StorageFull(AppError):
    status_code = 507
    code = "storage_full"

    def __init__(self):
        super().__init__("This demo's storage is full, so it can't take new manuals right now.")


class InvalidUpload(AppError):
    status_code = 400
    code = "invalid_upload"


class UploadTooLarge(AppError):
    status_code = 413
    code = "upload_too_large"


class InvalidQuery(AppError):
    status_code = 400
    code = "invalid_query"


class ChatNotFound(AppError):
    status_code = 404
    code = "chat_not_found"

    def __init__(self):
        super().__init__("This conversation doesn't exist.")


class AiOff(AppError):
    status_code = 503
    code = "ai_off"

    def __init__(self):
        super().__init__("Guided help is switched off on this server. Search still works.")


class AiUnavailable(AppError):
    status_code = 503
    code = "ai_unavailable"

    def __init__(self):
        super().__init__("Guided help isn't responding right now. The pages below still work.")


class AiBusy(AppError):
    status_code = 503
    code = "ai_busy"

    def __init__(self):
        super().__init__("Guided help is busy, or today's free AI limit is used up. Please try again later. The pages below still work.")


class AiLimit(AppError):
    status_code = 429
    code = "ai_limit"

    def __init__(self, message: str = "Today's limit for guided help is reached. Search still works, and help is back tomorrow."):
        super().__init__(message)


class DatabaseUnavailable(AppError):
    status_code = 503
    code = "database_unavailable"

    def __init__(self):
        super().__init__("The database is unavailable. Please try again later.")
