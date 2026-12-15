"""Factory for creating the validated, quota-aware Gemini provider without fallback."""

from __future__ import annotations

from typing import Any, Mapping

from part_b.providers.base import ConfigurationError, LLMProvider, LLMResult
from part_b.providers.config import ProviderConfig, load_provider_config
from part_b.providers.gemini import GeminiProvider
from part_b.providers.quota import QuotaTracker


def create_provider(
    provider_name: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    load_env: bool = True,
    quota_tracker: QuotaTracker | None = None,
    client: Any | None = None,
) -> LLMProvider:
    """Validate configuration and construct the permitted Gemini provider."""
    config: ProviderConfig = load_provider_config(
        provider_override=provider_name,
        env=env,
        load_env=load_env,
    )
    if quota_tracker is not None:
        tracker = quota_tracker
    else:
        # Only initialize a brand-new state file if neither state nor anchor exists yet.
        is_brand_new = not config.quota_state_path.exists() and (
            config.quota_anchor_path is None or not config.quota_anchor_path.exists()
        )
        tracker = QuotaTracker(
            config.quota_state_path,
            anchor_path=config.quota_anchor_path,
            create_if_missing=is_brand_new,
        )

    if config.provider == "gemini":
        return GeminiProvider(
            api_key=config.api_key,
            model=config.model,
            quota_limits=config.quota_limits,
            quota_tracker=tracker,
            pricing_inr=config.pricing_inr,
            max_budget_inr=config.max_budget_inr,
            allow_live_api_calls=config.allow_live_api_calls,
            client=client,
        )
    raise ConfigurationError(
        f"Unsupported provider {config.provider!r}.",
        provider=config.provider,
    )


def generate_with_configured_provider(
    system: str,
    user: str,
    *,
    provider_name: str | None = None,
    env: Mapping[str, str] | None = None,
    load_env: bool = True,
    quota_tracker: QuotaTracker | None = None,
    client: Any | None = None,
) -> LLMResult:
    """Run one completion using the configured Gemini provider without fallback."""
    provider = create_provider(
        provider_name=provider_name,
        env=env,
        load_env=load_env,
        quota_tracker=quota_tracker,
        client=client,
    )
    return provider.generate(system=system, user=user)
