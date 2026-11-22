from typing import Literal

LoadErrorCode = Literal["too_large", "unsupported_type", "password_protected", "corrupt", "empty", "no_rows",
                        "sheet_not_found"]


class LoadError(Exception):
    """Raised when a file cannot be loaded. `message` is plain English and says what to do."""

    def __init__(self, code: LoadErrorCode, message: str):
        super().__init__(message)
        self.code: LoadErrorCode = code
        self.message = message
