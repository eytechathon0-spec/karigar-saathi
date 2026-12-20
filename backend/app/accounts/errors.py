from __future__ import annotations

STATUS = {
    "invalid_phone": 422,
    "invalid_pin": 422,
    "weak_pin": 422,
    "consent_required": 422,
    "phone_taken": 409,
    "bad_credentials": 401,
    "invalid_token": 401,
    "token_expired": 401,
    "account_locked": 429,
    "assessment_not_found": 404,
    "session_not_found": 404,
    "unknown_scenario": 404,
}


class AccountError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def status_code(self) -> int:
        return STATUS.get(self.code, 400)
