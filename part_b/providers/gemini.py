"""Google Gemini AI provider adapter for Part B using the official google-genai SDK."""

from __future__ import annotations

import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from part_b.providers.base import (
    AuthenticationError,
    LiveCallsDisabledError,
    LLMProvider,
    LLMResult,
    ModelUnavailableError,
    ProviderError,
    ProviderNetworkError,
    QuotaExhaustedError,
    RateLimitError,
    extract_retry_after,
    sanitize_error_message,
)
from part_b.providers.config import (
    PricingRatesINR,
    QuotaLimits,
    validate_live_pricing_and_budget,
)
from part_b.providers.quota import (
    QuotaReservation,
    QuotaTracker,
    estimate_tokens,
)


def _is_daily_quota_message(message: str) -> bool:
    lowered = message.lower()
    return any(
        term in lowered
        for term in ("daily", "per day", "rpd", "tpd", "exceeded your current quota")
    )


class GeminiProvider(LLMProvider):
    """Gemini provider adapter wrapping google.genai.Client without paid fallback."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        quota_limits: QuotaLimits,
        quota_tracker: QuotaTracker,
        pricing_inr: PricingRatesINR | None = None,
        max_budget_inr: float = 0.0,
        allow_live_api_calls: bool = False,
        client: Any | None = None,
    ) -> None:
        super().__init__(model=model)
        self._api_key = api_key
        self._quota_limits = quota_limits
        self._quota_tracker = quota_tracker
        self._pricing_inr = pricing_inr
        self._max_budget_inr = max_budget_inr
        self._allow_live_api_calls = allow_live_api_calls
        if client is not None:
            self._client = client
        else:
            # Configure attempts=1 so HTTP 429 is never retried automatically by the SDK.
            http_options = genai_types.HttpOptions(
                retry_options=genai_types.HttpRetryOptions(attempts=1)
            )
            self._client = genai.Client(api_key=api_key, http_options=http_options)

    def generate(self, system: str, user: str) -> LLMResult:
        """Send system and user prompts to Gemini and return standardized LLMResult."""
        if not self._allow_live_api_calls:
            raise LiveCallsDisabledError(
                "Live API calls are disabled by default (zero-spend guard). "
                "Set ALLOW_LIVE_API_CALLS=true locally to opt in explicitly.",
                provider=self.provider_name,
            )

        validated_pricing = validate_live_pricing_and_budget(
            self._pricing_inr,
            self._max_budget_inr,
            provider=self.provider_name,
        )

        # Build request config locally before reserving quota so local config errors never
        # strand a reservation.
        config = genai_types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=self._quota_limits.max_output_tokens,
        )

        estimated_in = estimate_tokens(f"{system}\n{user}")
        reservation = self._quota_tracker.check_and_reserve(
            self.provider_name,
            self.model,
            self._quota_limits,
            estimated_input_tokens=estimated_in,
            pricing=validated_pricing,
            max_budget_inr=self._max_budget_inr,
        )

        start = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=user,
                config=config,
            )
        except genai_errors.APIError as exc:
            self._handle_api_error(exc, reservation)
        except (OSError, TimeoutError, ConnectionError) as exc:
            self._quota_tracker.mark_ambiguous(
                reservation, reason="network_or_timeout_error"
            )
            raise ProviderNetworkError(
                sanitize_error_message(
                    f"Gemini network error: {exc}", [self._api_key]
                ),
                provider=self.provider_name,
            ) from exc
        except Exception as exc:
            msg = sanitize_error_message(str(exc), [self._api_key])
            lowered = msg.lower()
            is_network = any(
                k in lowered for k in ("timeout", "connection", "network", "dns")
            )
            self._quota_tracker.mark_ambiguous(
                reservation,
                reason="network_exception" if is_network else "unexpected_sdk_exception",
            )
            if is_network:
                raise ProviderNetworkError(
                    f"Gemini network error: {msg}",
                    provider=self.provider_name,
                ) from exc
            raise ProviderError(
                f"Gemini request failed: {msg}",
                provider=self.provider_name,
            ) from exc

        latency_s = round(time.perf_counter() - start, 3)
        text = getattr(response, "text", None) or ""
        usage = getattr(response, "usage_metadata", None)
        raw_in = getattr(usage, "prompt_token_count", None) if usage is not None else None
        raw_out = (
            getattr(usage, "candidates_token_count", None) if usage is not None else None
        )
        input_tokens = int(raw_in) if raw_in is not None else None
        output_tokens = int(raw_out) if raw_out is not None else None

        self._quota_tracker.reconcile_completed(
            reservation,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            response_text=text,
            pricing=validated_pricing,
            limits=self._quota_limits,
        )

        return LLMResult(
            provider=self.provider_name,
            model=self.model,
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_s=latency_s,
        )

    def _handle_api_error(
        self,
        exc: genai_errors.APIError,
        reservation: QuotaReservation,
    ) -> None:
        code = getattr(exc, "code", None)
        status_text = (getattr(exc, "status", None) or "").upper()
        raw_msg = getattr(exc, "message", None) or str(exc)
        msg = sanitize_error_message(raw_msg, [self._api_key])

        if code in (401, 403) or status_text in {"UNAUTHENTICATED", "PERMISSION_DENIED"}:
            self._quota_tracker.mark_failed_before_dispatch(
                reservation,
                reason=f"authentication_error_{code or status_text}",
                limits=self._quota_limits,
            )
            raise AuthenticationError(
                f"Gemini authentication failed: {msg}",
                provider=self.provider_name,
                status_code=code,
            ) from exc

        if code == 404 or status_text == "NOT_FOUND" or (
            code == 400 and "model" in msg.lower()
        ):
            self._quota_tracker.mark_failed_before_dispatch(
                reservation,
                reason=f"model_unavailable_{code or status_text}",
                limits=self._quota_limits,
            )
            raise ModelUnavailableError(
                f"Gemini model {self.model!r} is unavailable: {msg}",
                provider=self.provider_name,
                status_code=code,
            ) from exc

        if code == 429 or status_text == "RESOURCE_EXHAUSTED":
            self._quota_tracker.mark_failed_before_dispatch(
                reservation,
                reason="rate_limit_429",
                limits=self._quota_limits,
            )
            retry_after = extract_retry_after(getattr(exc, "response", None))
            is_daily = _is_daily_quota_message(msg)
            self._quota_tracker.record_rate_limit(
                self.provider_name,
                self.model,
                retry_after=retry_after,
                daily_exhausted=is_daily,
                limits=self._quota_limits,
            )
            if is_daily:
                raise QuotaExhaustedError(
                    f"Gemini quota exhausted: {msg}",
                    provider=self.provider_name,
                    status_code=429,
                    retry_after=retry_after,
                ) from exc
            raise RateLimitError(
                f"Gemini rate limit exceeded (HTTP 429): {msg}",
                provider=self.provider_name,
                status_code=429,
                retry_after=retry_after,
            ) from exc

        if code == 400:
            self._quota_tracker.mark_failed_before_dispatch(
                reservation,
                reason="bad_request_400",
                limits=self._quota_limits,
            )
            raise ProviderError(
                f"Gemini bad request (400): {msg}",
                provider=self.provider_name,
                status_code=code,
            ) from exc

        # 5xx or unrecognized API errors are ambiguous: preserve full reservation.
        self._quota_tracker.mark_ambiguous(
            reservation,
            reason=f"api_error_{code or status_text or 'unknown'}",
        )
        raise ProviderError(
            f"Gemini API error ({code or status_text or 'unknown'}): {msg}",
            provider=self.provider_name,
            status_code=code,
        ) from exc
