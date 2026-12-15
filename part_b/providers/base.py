"""Abstract base interfaces, standardized results, and errors for AI providers."""

from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any, Iterable

_BEARER_PATTERN = re.compile(r"(?i)\b(bearer\s+)[^\s,;\"']+")
_AUTH_HEADER_PATTERN = re.compile(
    r"(?i)(['\"]?(?:authorization|x-api-key|x-goog-api-key)['\"]?\s*[:=]\s*['\"]?)([^'\"\r\n,;\}]+)"
)
_KEY_QUERY_PATTERN = re.compile(
    r"(?i)([?&](?:key|api_key)=)([^&\s'\"]+)"
)
_KNOWN_KEY_PREFIX_PATTERN = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{10,}|gsk_[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,})\b"
)


def sanitize_error_message(message: str, secrets: Iterable[str] = ()) -> str:
    """Redact configured secrets, bearer tokens, auth headers, and API key patterns."""
    cleaned = str(message)
    for secret in secrets:
        if secret and len(secret.strip()) >= 4:
            cleaned = cleaned.replace(secret.strip(), "[REDACTED]")
    cleaned = _BEARER_PATTERN.sub(r"\1[REDACTED]", cleaned)
    cleaned = _AUTH_HEADER_PATTERN.sub(r"\1[REDACTED]", cleaned)
    cleaned = _KEY_QUERY_PATTERN.sub(r"\1[REDACTED]", cleaned)
    cleaned = _KNOWN_KEY_PREFIX_PATTERN.sub("[REDACTED]", cleaned)
    return cleaned


def extract_retry_after(response: Any) -> float | None:
    """Parse Retry-After seconds from an HTTP response object if present."""
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        seconds = float(text)
        return max(0.0, seconds)
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
        return max(0.0, round(dt.timestamp() - time.time(), 2))


@dataclass(frozen=True)
class LLMResult:
    """Standardized response payload returned by every AI provider adapter."""

    provider: str
    model: str
    text: str
    input_tokens: int | None
    output_tokens: int | None
    latency_s: float


class ProviderError(Exception):
    """Base exception for all provider configuration, quota, and API failures."""

    error_type = "provider_error"

    def __init__(
        self,
        message: str,
        *,
        provider: str = "",
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


class ConfigurationError(ProviderError):
    """Raised when provider selection, model, API key, live opt-in, or config is invalid."""

    error_type = "configuration_error"


class LiveCallsDisabledError(ConfigurationError):
    """Raised when live API calls are attempted without explicit local opt-in."""

    error_type = "live_calls_disabled"


class BudgetExceededError(ProviderError):
    """Raised when projected or accumulated spend would exceed the local budget guard."""

    error_type = "budget_exceeded_error"


class QuotaStateError(ProviderError):
    """Raised fail-closed when quota state is missing, unreadable, malformed, or mismatched."""

    error_type = "quota_state_error"


class AuthenticationError(ProviderError):
    """Raised on HTTP 401/403 or invalid provider credentials."""

    error_type = "authentication_error"


class RateLimitError(ProviderError):
    """Raised on HTTP 429 or per-minute rate limit enforcement."""

    error_type = "rate_limit_error"


class QuotaExhaustedError(ProviderError):
    """Raised when daily or API-reported free-tier quota is exhausted."""

    error_type = "quota_exhausted_error"


class ModelUnavailableError(ProviderError):
    """Raised when the configured model ID is unavailable or not found."""

    error_type = "model_unavailable_error"


class ProviderNetworkError(ProviderError):
    """Raised on network connectivity, DNS, TLS, or timeout failures."""

    error_type = "network_error"


class LLMProvider(ABC):
    """Abstract base class implemented by all Part B LLM provider adapters."""

    provider_name: str

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    def generate(self, system: str, user: str) -> LLMResult:
        """Generate a completion using a system prompt and user prompt."""
