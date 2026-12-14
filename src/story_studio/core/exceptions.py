"""Typed exceptions and stable CLI exit codes for AI Story Studio."""

from __future__ import annotations

from typing import Any


class StoryStudioError(Exception):
    """Base exception carrying error category, stable code, and CLI exit code."""

    exit_code: int = 1
    category: str = "internal_error"
    code: str = "INTERNAL_ERROR"
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        category: str | None = None,
        retryable: bool | None = None,
        suggested_action: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if category is not None:
            self.category = category
        if retryable is not None:
            self.retryable = retryable
        self.suggested_action = suggested_action
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "category": self.category,
            "message": self.message,
            "retryable": self.retryable,
            "suggested_action": self.suggested_action,
            "details": self.details,
        }


class ValidationError(StoryStudioError):
    exit_code = 2
    category = "invalid_input"
    code = "INVALID_INPUT"


class SourceUnavailableError(StoryStudioError):
    exit_code = 3
    category = "source_unavailable"
    code = "SOURCE_UNAVAILABLE"


class BudgetExceededError(StoryStudioError):
    exit_code = 4
    category = "budget_exceeded"
    code = "BUDGET_EXCEEDED"


class UnsupportedCapabilityError(StoryStudioError):
    exit_code = 5
    category = "unsupported_capability"
    code = "UNSUPPORTED_CAPABILITY"


class ProviderError(StoryStudioError):
    exit_code = 6
    category = "provider_unavailable"
    code = "PROVIDER_UNAVAILABLE"
    retryable = True


class RightsConfirmationError(StoryStudioError):
    exit_code = 7
    category = "policy_gate"
    code = "RIGHTS_CONFIRMATION_REQUIRED"


class StorageError(StoryStudioError):
    exit_code = 1
    category = "storage_export_failed"
    code = "STORAGE_ERROR"


class JobInterruptedError(StoryStudioError):
    exit_code = 6
    category = "job_interrupted"
    code = "JOB_INTERRUPTED"
    retryable = True
