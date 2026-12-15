"""Modular Gemini AI provider package for Part B with lazy exports."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from part_b.providers.base import (
        AuthenticationError,
        BudgetExceededError,
        ConfigurationError,
        LiveCallsDisabledError,
        LLMProvider,
        LLMResult,
        ModelUnavailableError,
        ProviderError,
        ProviderNetworkError,
        QuotaExhaustedError,
        QuotaStateError,
        RateLimitError,
        sanitize_error_message,
    )
    from part_b.providers.config import (
        ALLOWED_PROVIDERS,
        DEFAULT_MODELS,
        DEFAULT_PRICING_INR,
        DEFAULT_QUOTA_LIMITS,
        HARD_BUDGET_CEILING_INR,
        PricingRatesINR,
        ProviderConfig,
        QuotaLimits,
        load_provider_config,
        validate_live_pricing_and_budget,
        validate_positive_pricing,
    )
    from part_b.providers.factory import (
        create_provider,
        generate_with_configured_provider,
    )
    from part_b.providers.gemini import GeminiProvider
    from part_b.providers.quota import (
        QuotaReservation,
        QuotaTracker,
        estimate_tokens,
        gemini_day_key,
    )

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "AuthenticationError": ("part_b.providers.base", "AuthenticationError"),
    "BudgetExceededError": ("part_b.providers.base", "BudgetExceededError"),
    "ConfigurationError": ("part_b.providers.base", "ConfigurationError"),
    "LiveCallsDisabledError": ("part_b.providers.base", "LiveCallsDisabledError"),
    "LLMProvider": ("part_b.providers.base", "LLMProvider"),
    "LLMResult": ("part_b.providers.base", "LLMResult"),
    "ModelUnavailableError": ("part_b.providers.base", "ModelUnavailableError"),
    "ProviderError": ("part_b.providers.base", "ProviderError"),
    "ProviderNetworkError": ("part_b.providers.base", "ProviderNetworkError"),
    "QuotaExhaustedError": ("part_b.providers.base", "QuotaExhaustedError"),
    "QuotaStateError": ("part_b.providers.base", "QuotaStateError"),
    "RateLimitError": ("part_b.providers.base", "RateLimitError"),
    "sanitize_error_message": ("part_b.providers.base", "sanitize_error_message"),
    "ALLOWED_PROVIDERS": ("part_b.providers.config", "ALLOWED_PROVIDERS"),
    "DEFAULT_MODELS": ("part_b.providers.config", "DEFAULT_MODELS"),
    "DEFAULT_PRICING_INR": ("part_b.providers.config", "DEFAULT_PRICING_INR"),
    "DEFAULT_QUOTA_LIMITS": ("part_b.providers.config", "DEFAULT_QUOTA_LIMITS"),
    "HARD_BUDGET_CEILING_INR": ("part_b.providers.config", "HARD_BUDGET_CEILING_INR"),
    "PricingRatesINR": ("part_b.providers.config", "PricingRatesINR"),
    "ProviderConfig": ("part_b.providers.config", "ProviderConfig"),
    "QuotaLimits": ("part_b.providers.config", "QuotaLimits"),
    "load_provider_config": ("part_b.providers.config", "load_provider_config"),
    "validate_live_pricing_and_budget": (
        "part_b.providers.config",
        "validate_live_pricing_and_budget",
    ),
    "validate_positive_pricing": (
        "part_b.providers.config",
        "validate_positive_pricing",
    ),
    "create_provider": ("part_b.providers.factory", "create_provider"),
    "generate_with_configured_provider": (
        "part_b.providers.factory",
        "generate_with_configured_provider",
    ),
    "GeminiProvider": ("part_b.providers.gemini", "GeminiProvider"),
    "QuotaReservation": ("part_b.providers.quota", "QuotaReservation"),
    "QuotaTracker": ("part_b.providers.quota", "QuotaTracker"),
    "estimate_tokens": ("part_b.providers.quota", "estimate_tokens"),
    "gemini_day_key": ("part_b.providers.quota", "gemini_day_key"),
}

__all__ = list(_EXPORT_MAP.keys())


def __getattr__(name: str) -> Any:
    target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    module = import_module(module_name)
    return getattr(module, attr_name)
