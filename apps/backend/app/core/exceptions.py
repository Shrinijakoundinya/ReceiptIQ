class ReceiptIQException(Exception):
    """Base exception for all ReceiptIQ errors."""

    def __init__(self, message: str, status_code: int = 500, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class FileValidationError(ReceiptIQException):
    """Raised when an uploaded file fails validation."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, status_code=400, details=details)


class FileTooLargeError(FileValidationError):
    """Raised when file exceeds size limits."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, details=details)
        self.status_code = 413


class UnsupportedMediaTypeError(FileValidationError):
    """Raised when file signature or MIME type is unsupported."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message, details=details)
        self.status_code = 415


class ResourceNotFoundError(ReceiptIQException):
    """Raised when an entity is not found."""

    def __init__(self, message: str = "Resource not found", details: dict | None = None):
        super().__init__(message, status_code=404, details=details)


class ProcessingError(ReceiptIQException):
    """Raised when image processing, OCR, or extraction fails."""

    def __init__(self, message: str, status_code: int = 422, details: dict | None = None):
        super().__init__(message, status_code=status_code, details=details)

