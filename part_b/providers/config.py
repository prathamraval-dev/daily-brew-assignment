"""Centralized Gemini provider configuration, .env loading, and startup validation."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from part_b.providers.base import BudgetExceededError, ConfigurationError

ALLOWED_PROVIDERS = ("gemini",)

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
}

DEFAULT_QUOTA_STATE_PATH = "eval/results/quota_state.json"
DEFAULT_QUOTA_ANCHOR_PATH = "eval/results/.quota_anchor.json"
DEFAULT_MAX_OUTPUT_TOKENS = 512
HARD_BUDGET_CEILING_INR = 200.0

_PLACEHOLDER_PREFIXES = ("your_", "replace_with_")
_TRUTHY_VALUES = {"1", "true", "yes", "on"}
_FALSY_VALUES = {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class QuotaLimits:
    """Editable Gemini rate, daily quota, and output token bounds (0 = disabled)."""

    requests_per_minute: int = 0
    requests_per_day: int = 0
    tokens_per_minute: int = 0
    tokens_per_day: int = 0
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS


@dataclass(frozen=True)
class PricingRatesINR:
    """Editable reference token pricing (INR per 1M tokens) for local budget estimates."""

    input_per_1m_inr: float = 0.0
    output_per_1m_inr: float = 0.0

    def estimate_cost_inr(self, input_tokens: int, output_tokens: int) -> float:
        """Compute conservative INR cost estimate for input and output token counts."""
        return (
            (max(0, input_tokens) / 1_000_000.0) * self.input_per_1m_inr
            + (max(0, output_tokens) / 1_000_000.0) * self.output_per_1m_inr
        )


def _is_valid_positive_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) > 0.0
    )


def validate_positive_pricing(
    pricing_inr: Any,
    *,
    provider: str = "",
) -> PricingRatesINR:
    """Validate that pricing rates are finite and strictly positive (> 0)."""
    if not isinstance(pricing_inr, PricingRatesINR):
        raise ConfigurationError(
            "Valid non-zero PricingRatesINR must be provided.",
            provider=provider,
        )
    if not _is_valid_positive_number(pricing_inr.input_per_1m_inr) or not _is_valid_positive_number(
        pricing_inr.output_per_1m_inr
    ):
        raise ConfigurationError(
            "Pricing requires finite, strictly positive (> 0) input and output rates.",
            provider=provider,
        )
    return pricing_inr


def validate_live_pricing_and_budget(
    pricing_inr: Any,
    max_budget_inr: Any,
    *,
    provider: str = "",
) -> PricingRatesINR:
    """Validate pricing rates and budget ceiling on every live-call path."""
    validated_pricing = validate_positive_pricing(pricing_inr, provider=provider)
    if (
        not isinstance(max_budget_inr, (int, float))
        or isinstance(max_budget_inr, bool)
        or not math.isfinite(float(max_budget_inr))
        or float(max_budget_inr) < 0.0
    ):
        raise ConfigurationError(
            "max_budget_inr must be a finite number >= 0.",
            provider=provider,
        )
    budget = float(max_budget_inr)
    if budget >= HARD_BUDGET_CEILING_INR:
        raise BudgetExceededError(
            f"Configured budget ({budget}) must be strictly below ₹{HARD_BUDGET_CEILING_INR:.0f}.",
            provider=provider,
        )
    if budget <= 0.0:
        raise BudgetExceededError(
            "Local budget guard is ₹0.00 (zero-spend default); live requests are blocked.",
            provider=provider,
        )
    return validated_pricing


# Default local limits reflect the observed project dashboard / published Gemini docs as local
# safeguards. Provider-side account limits and billing status remain authoritative.
DEFAULT_QUOTA_LIMITS: dict[str, QuotaLimits] = {
    "gemini": QuotaLimits(
        requests_per_minute=15,
        requests_per_day=500,
        tokens_per_minute=250_000,
        tokens_per_day=0,
        max_output_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
    ),
}

# Published reference pay-as-you-go rates converted conservatively (~90 INR/USD) so local budget
# estimates do not silently assume zero cost when an external account might have billing active.
DEFAULT_PRICING_INR: dict[str, PricingRatesINR] = {
    "gemini": PricingRatesINR(input_per_1m_inr=27.0, output_per_1m_inr=225.0),
}


@dataclass(frozen=True)
class ProviderConfig:
    """Validated runtime configuration for the permitted Gemini provider."""

    provider: str
    model: str
    api_key: str
    quota_limits: QuotaLimits
    pricing_inr: PricingRatesINR
    max_budget_inr: float
    allow_live_api_calls: bool
    quota_state_path: Path
    quota_anchor_path: Path | None

    def __repr__(self) -> str:
        # Never expose API keys in repr, logs, or tracebacks.
        return (
            f"ProviderConfig(provider={self.provider!r}, model={self.model!r}, "
            f"api_key='***', max_budget_inr={self.max_budget_inr!r}, "
            f"allow_live_api_calls={self.allow_live_api_calls!r}, "
            f"quota_limits={self.quota_limits!r}, "
            f"quota_state_path={str(self.quota_state_path)!r})"
        )


def load_local_env(env_path: str | Path = ".env") -> None:
    """Load key=value pairs from .env into os.environ without overriding existing vars."""
    path = Path(env_path)
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _is_missing_secret(value: str | None) -> bool:
    if value is None:
        return True
    cleaned = value.strip()
    if not cleaned:
        return True
    lowered = cleaned.lower()
    return any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES)


def _parse_bool(env: Mapping[str, str], key: str, default: bool, provider: str) -> bool:
    raw = env.get(key)
    if raw is None:
        return default
    cleaned = raw.strip().lower()
    if cleaned in _TRUTHY_VALUES:
        return True
    if cleaned in _FALSY_VALUES:
        return False
    raise ConfigurationError(
        f"Configuration error: {key} must be a boolean ('true' or 'false').",
        provider=provider,
    )


def _parse_int(
    env: Mapping[str, str],
    key: str,
    default: int,
    provider: str,
    *,
    minimum: int = 0,
) -> int:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(
            f"Configuration error: {key} must be an integer.",
            provider=provider,
        ) from exc
    if parsed < minimum:
        raise ConfigurationError(
            f"Configuration error: {key} must be >= {minimum}.",
            provider=provider,
        )
    return parsed


def _parse_float(
    env: Mapping[str, str],
    key: str,
    default: float,
    provider: str,
    *,
    strictly_positive: bool = False,
) -> float:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = float(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(
            f"Configuration error: {key} must be a finite number.",
            provider=provider,
        ) from exc
    if not math.isfinite(parsed):
        raise ConfigurationError(
            f"Configuration error: {key} must be finite.",
            provider=provider,
        )
    if strictly_positive and parsed <= 0.0:
        raise ConfigurationError(
            f"Configuration error: {key} must be strictly > 0.",
            provider=provider,
        )
    if parsed < 0.0:
        raise ConfigurationError(
            f"Configuration error: {key} must be >= 0.",
            provider=provider,
        )
    return parsed


def load_provider_config(
    provider_override: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    load_env: bool = True,
    env_path: str | Path = ".env",
) -> ProviderConfig:
    """Load and validate configuration for the permitted Gemini provider."""
    if env is None:
        if load_env:
            load_local_env(env_path)
        env_map: Mapping[str, str] = os.environ
    else:
        env_map = env

    raw_provider = (
        provider_override
        if provider_override is not None
        else env_map.get("LLM_PROVIDER", "gemini")
    )
    provider = raw_provider.strip().lower()
    if provider not in ALLOWED_PROVIDERS:
        allowed = ", ".join(ALLOWED_PROVIDERS)
        raise ConfigurationError(
            f"Unsupported LLM_PROVIDER {raw_provider!r}. Permitted provider: {allowed}.",
            provider=provider,
        )

    prefix = provider.upper()
    api_key = env_map.get(f"{prefix}_API_KEY", "").strip()
    if _is_missing_secret(api_key):
        raise ConfigurationError(
            f"Missing {prefix}_API_KEY for provider {provider!r}. Set it in local .env.",
            provider=provider,
        )

    default_model = DEFAULT_MODELS[provider]
    model = env_map.get(f"{prefix}_MODEL", default_model).strip() or default_model

    defaults = DEFAULT_QUOTA_LIMITS[provider]
    global_max_out = _parse_int(
        env_map,
        "LLM_MAX_OUTPUT_TOKENS",
        defaults.max_output_tokens,
        provider,
        minimum=1,
    )
    max_output_tokens = _parse_int(
        env_map,
        f"{prefix}_MAX_OUTPUT_TOKENS",
        global_max_out,
        provider,
        minimum=1,
    )

    quota_limits = QuotaLimits(
        requests_per_minute=_parse_int(
            env_map, f"{prefix}_RPM_LIMIT", defaults.requests_per_minute, provider
        ),
        requests_per_day=_parse_int(
            env_map, f"{prefix}_RPD_LIMIT", defaults.requests_per_day, provider
        ),
        tokens_per_minute=_parse_int(
            env_map, f"{prefix}_TPM_LIMIT", defaults.tokens_per_minute, provider
        ),
        tokens_per_day=_parse_int(
            env_map, f"{prefix}_TPD_LIMIT", defaults.tokens_per_day, provider
        ),
        max_output_tokens=max_output_tokens,
    )

    rate_defaults = DEFAULT_PRICING_INR[provider]
    pricing_inr = PricingRatesINR(
        input_per_1m_inr=_parse_float(
            env_map,
            f"{prefix}_INPUT_COST_PER_1M_INR",
            rate_defaults.input_per_1m_inr,
            provider,
            strictly_positive=True,
        ),
        output_per_1m_inr=_parse_float(
            env_map,
            f"{prefix}_OUTPUT_COST_PER_1M_INR",
            rate_defaults.output_per_1m_inr,
            provider,
            strictly_positive=True,
        ),
    )

    # Zero-spend default (0.0); values >= 200.0 violate the strict < ₹200 ceiling.
    max_budget_inr = _parse_float(env_map, "MAX_API_BUDGET_INR", 0.0, provider)
    if max_budget_inr >= HARD_BUDGET_CEILING_INR:
        raise ConfigurationError(
            f"MAX_API_BUDGET_INR ({max_budget_inr}) must be strictly below ₹{HARD_BUDGET_CEILING_INR:.0f}.",
            provider=provider,
        )

    allow_live_api_calls = _parse_bool(env_map, "ALLOW_LIVE_API_CALLS", False, provider)

    state_raw = env_map.get("LLM_QUOTA_STATE_PATH", DEFAULT_QUOTA_STATE_PATH).strip()
    quota_state_path = Path(state_raw or DEFAULT_QUOTA_STATE_PATH)

    anchor_raw = env_map.get("LLM_QUOTA_ANCHOR_PATH")
    if anchor_raw is not None:
        quota_anchor_path: Path | None = (
            Path(anchor_raw.strip()) if anchor_raw.strip() else None
        )
    elif env is None:
        quota_anchor_path = Path(DEFAULT_QUOTA_ANCHOR_PATH)
    else:
        quota_anchor_path = None

    return ProviderConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        quota_limits=quota_limits,
        pricing_inr=pricing_inr,
        max_budget_inr=max_budget_inr,
        allow_live_api_calls=allow_live_api_calls,
        quota_state_path=quota_state_path,
        quota_anchor_path=quota_anchor_path,
    )
