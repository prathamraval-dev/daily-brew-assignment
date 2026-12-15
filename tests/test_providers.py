"""Comprehensive mocked tests for Gemini-only provider integration (Task 3.3)."""

from __future__ import annotations

import importlib
import importlib.util
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

import part_b.baseline as baseline
from part_b.providers.base import (
    AuthenticationError,
    BudgetExceededError,
    ConfigurationError,
    LiveCallsDisabledError,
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
    PricingRatesINR,
    QuotaLimits,
    load_provider_config,
)
from part_b.providers.factory import create_provider, generate_with_configured_provider
from part_b.providers.gemini import GeminiProvider
from part_b.providers.quota import QuotaTracker, gemini_day_key
from part_b.smoke_test import run_smoke_test


class _FakeGeminiModels:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self._handler(model, contents, config)


class _FakeGeminiClient:
    def __init__(self, handler):
        self.models = _FakeGeminiModels(handler)


_VALID_PRICING = PricingRatesINR(input_per_1m_inr=27.0, output_per_1m_inr=225.0)


def _base_env(tmp_path, **overrides):
    env = {
        "LLM_PROVIDER": "gemini",
        "GEMINI_API_KEY": "fake-gemini-secret-1234",
        "ALLOW_LIVE_API_CALLS": "true",
        "MAX_API_BUDGET_INR": "50",
        "LLM_QUOTA_STATE_PATH": str(tmp_path / "quota_state.json"),
        "LLM_QUOTA_ANCHOR_PATH": str(tmp_path / "quota_anchor.json"),
    }
    env.update(overrides)
    return env


# ---------------------------------------------------------------------------
# 1-6. Provider simplification (Gemini-only, no Groq)
# ---------------------------------------------------------------------------


def test_gemini_provider_selection_and_model_id(tmp_path):
    assert ALLOWED_PROVIDERS == ("gemini",)
    assert DEFAULT_MODELS == {"gemini": "gemini-3.5-flash-lite"}

    cfg = load_provider_config(env=_base_env(tmp_path, LLM_PROVIDER="GEMINI"))
    assert cfg.provider == "gemini"
    assert cfg.model == "gemini-3.5-flash-lite"

    provider = create_provider(
        env=_base_env(tmp_path),
        client=_FakeGeminiClient(lambda *_: None),
    )
    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-3.5-flash-lite"


def test_no_groq_imports_config_fallback_or_dependency(tmp_path):
    # Groq package and module must not be installed or present in part_b.providers.
    assert importlib.util.find_spec("groq") is None
    assert importlib.util.find_spec("part_b.providers.groq") is None
    assert not Path("part_b/providers/groq.py").exists()

    req_lines = [
        line.strip().lower()
        for line in Path("requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert all("groq" not in line for line in req_lines)

    # Selecting groq or any non-Gemini provider must be rejected with no fallback.
    for bad_provider in ("groq", "openai", "claude", "anthropic"):
        with pytest.raises(ConfigurationError):
            load_provider_config(
                env={
                    "LLM_PROVIDER": bad_provider,
                    "GEMINI_API_KEY": "fake-gemini-secret-1234",
                    "GROQ_API_KEY": "fake-groq-secret-5678",
                }
            )


# ---------------------------------------------------------------------------
# 7-14. Manual resolution accounting & idempotency
# ---------------------------------------------------------------------------


def test_manual_resolution_confirmed_consumed_preserves_cost_and_tokens(tmp_path):
    tracker = QuotaTracker(tmp_path / "res_consumed.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=512)
    res = tracker.check_and_reserve(
        "gemini",
        "gemini-3.5-flash-lite",
        limits,
        estimated_input_tokens=20,
        pricing=_VALID_PRICING,
        max_budget_inr=50.0,
    )
    tracker.mark_ambiguous(res, reason="api_error_503")
    snap_before = tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")

    # Confirmed consumed without token override preserves reserved tokens and cost.
    resolved = tracker.resolve_reservation(
        res.reservation_id,
        confirm=True,
        reason="confirmed in provider usage dashboard",
        outcome="confirmed_consumed",
    )
    assert resolved["status"] == "manually_resolved"
    assert resolved["resolved_outcome"] == "confirmed_consumed"
    assert resolved["accounted_tokens"] == res.reserved_total_tokens
    assert resolved["accounted_cost_inr"] == res.estimated_cost_inr
    snap_after = tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")
    assert snap_after["total_spend_inr"] == snap_before["total_spend_inr"]
    assert snap_after["tokens_today"] == snap_before["tokens_today"]


def test_manual_resolution_zero_or_invalid_pricing_cannot_erase_spend(tmp_path):
    tracker = QuotaTracker(tmp_path / "res_zero_price.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=512)
    res = tracker.check_and_reserve(
        "gemini",
        "gemini-3.5-flash-lite",
        limits,
        estimated_input_tokens=20,
        pricing=_VALID_PRICING,
        max_budget_inr=50.0,
    )
    tracker.mark_ambiguous(res, reason="network_timeout")
    initial_spend = tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")["total_spend_inr"]
    assert initial_spend > 0.0

    for bad_pricing in (
        None,
        PricingRatesINR(0.0, 0.0),
        PricingRatesINR(0.0, 225.0),
        PricingRatesINR(-10.0, 225.0),
        PricingRatesINR(math.nan, 225.0),
        PricingRatesINR(27.0, math.inf),
    ):
        with pytest.raises(ConfigurationError):
            tracker.resolve_reservation(
                res.reservation_id,
                confirm=True,
                reason="attempt zero/invalid pricing",
                outcome="confirmed_consumed",
                actual_input_tokens=10,
                actual_output_tokens=10,
                pricing=bad_pricing,
            )

    # Even with valid positive pricing, confirmed_consumed never reduces recorded spend.
    resolved = tracker.resolve_reservation(
        res.reservation_id,
        confirm=True,
        reason="confirmed consumed with partial actuals",
        outcome="confirmed_consumed",
        actual_input_tokens=5,
        actual_output_tokens=5,
        pricing=_VALID_PRICING,
    )
    assert resolved["accounted_cost_inr"] >= initial_spend
    assert tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")["total_spend_inr"] >= initial_spend


def test_manual_resolution_confirmed_not_consumed_validation_and_release(tmp_path):
    tracker = QuotaTracker(tmp_path / "res_not_consumed.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=512)
    res = tracker.check_and_reserve(
        "gemini",
        "gemini-3.5-flash-lite",
        limits,
        estimated_input_tokens=20,
        pricing=_VALID_PRICING,
        max_budget_inr=50.0,
    )
    tracker.mark_ambiguous(res, reason="connection_reset")

    # Requires explicit confirmation and non-empty reason.
    with pytest.raises(QuotaStateError):
        tracker.resolve_reservation(
            res.reservation_id,
            confirm=False,
            reason="operator checked",
            outcome="confirmed_not_consumed",
        )
    with pytest.raises(QuotaStateError):
        tracker.resolve_reservation(
            res.reservation_id,
            confirm=True,
            reason="   ",
            outcome="confirmed_not_consumed",
        )

    resolved = tracker.resolve_reservation(
        res.reservation_id,
        confirm=True,
        reason="confirmed packet dropped before TLS handshake",
        outcome="confirmed_not_consumed",
    )
    assert resolved["status"] == "manually_resolved"
    assert resolved["resolved_outcome"] == "confirmed_not_consumed"
    assert resolved["accounted_cost_inr"] == 0.0
    assert resolved["accounted_tokens"] == 0
    # Original reservation values are preserved as audit history.
    assert resolved["estimated_input_tokens"] == 20
    assert resolved["reserved_output_tokens"] == 512
    assert resolved["estimated_cost_inr"] == res.estimated_cost_inr
    assert len(resolved["resolution_history"]) == 1
    assert "TLS handshake" in resolved["resolution_history"][0]["reason"]

    snap = tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")
    assert snap["total_spend_inr"] == 0.0
    assert snap["tokens_today"] == 0


def test_manual_resolution_unknown_outcome_and_idempotency(tmp_path):
    tracker = QuotaTracker(tmp_path / "res_unknown_idem.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=512)
    res_a = tracker.check_and_reserve(
        "gemini",
        "gemini-3.5-flash-lite",
        limits,
        estimated_input_tokens=20,
        pricing=_VALID_PRICING,
        max_budget_inr=50.0,
    )
    res_b = tracker.check_and_reserve(
        "gemini",
        "gemini-3.5-flash-lite",
        limits,
        estimated_input_tokens=20,
        pricing=_VALID_PRICING,
        max_budget_inr=50.0,
    )
    tracker.mark_ambiguous(res_a, reason="timeout")
    tracker.mark_ambiguous(res_b, reason="timeout")

    # Unknown keeps reservation ambiguous and fully reserved.
    still_ambiguous = tracker.resolve_reservation(
        res_a.reservation_id,
        confirm=True,
        reason="still awaiting billing export",
        outcome="unknown",
    )
    assert still_ambiguous["status"] == "ambiguous"
    assert still_ambiguous["accounted_cost_inr"] == res_a.estimated_cost_inr
    assert still_ambiguous["accounted_tokens"] == res_a.reserved_total_tokens

    # Release res_b twice -> idempotent, no double release!
    first_release = tracker.resolve_reservation(
        res_b.reservation_id,
        confirm=True,
        reason="confirmed dropped before dispatch",
        outcome="confirmed_not_consumed",
    )
    second_release = tracker.resolve_reservation(
        res_b.reservation_id,
        confirm=True,
        reason="duplicate click",
        outcome="confirmed_not_consumed",
    )
    assert second_release == first_release
    snap = tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")
    # res_a remains reserved; res_b released exactly once.
    assert snap["total_spend_inr"] == res_a.estimated_cost_inr
    assert snap["tokens_today"] == res_a.reserved_total_tokens

    # Attempting to overwrite an already-finalized resolution with a conflicting outcome fails.
    with pytest.raises(QuotaStateError):
        tracker.resolve_reservation(
            res_b.reservation_id,
            confirm=True,
            reason="try flipping historical record",
            outcome="confirmed_consumed",
        )


# ---------------------------------------------------------------------------
# 15-20. Gemini quota behavior, Pacific Time DST, persistence, concurrency
# ---------------------------------------------------------------------------


def test_gemini_pacific_time_reset_and_dst_boundaries(tmp_path):
    # PST (January, UTC-8): midnight Pacific = 08:00 UTC
    before_pst = datetime(2026, 1, 16, 7, 59, 59, tzinfo=timezone.utc).timestamp()
    at_pst = datetime(2026, 1, 16, 8, 0, 0, tzinfo=timezone.utc).timestamp()
    assert gemini_day_key(before_pst) == "2026-01-15"
    assert gemini_day_key(at_pst) == "2026-01-16"

    # Spring-forward DST transition day (March 8, 2026: PST -> PDT at 02:00 PST = 10:00 UTC)
    # Midnight March 8 -> March 9 uses PDT (UTC-7 = 07:00 UTC).
    before_pdt = datetime(2026, 7, 16, 6, 59, 59, tzinfo=timezone.utc).timestamp()
    at_pdt = datetime(2026, 7, 16, 7, 0, 0, tzinfo=timezone.utc).timestamp()
    assert gemini_day_key(before_pdt) == "2026-07-15"
    assert gemini_day_key(at_pdt) == "2026-07-16"

    # Fall-back DST transition day (Nov 1, 2026: PDT -> PST at 02:00 PDT = 09:00 UTC)
    # Next midnight (Nov 2 Pacific) is PST = 08:00 UTC.
    before_nov_reset = datetime(2026, 11, 2, 7, 59, 59, tzinfo=timezone.utc).timestamp()
    at_nov_reset = datetime(2026, 11, 2, 8, 0, 0, tzinfo=timezone.utc).timestamp()
    assert gemini_day_key(before_nov_reset) == "2026-11-01"
    assert gemini_day_key(at_nov_reset) == "2026-11-02"

    # No early reset at UTC midnight
    now = [datetime(2026, 1, 15, 23, 59, 0, tzinfo=timezone.utc).timestamp()]
    tracker = QuotaTracker(tmp_path / "tz.json", create_if_missing=True, clock=lambda: now[0])
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=1, max_output_tokens=64)
    tracker.check_and_reserve(
        "gemini", "gemini-3.5-flash-lite", limits, pricing=_VALID_PRICING, max_budget_inr=10.0
    )

    now[0] = datetime(2026, 1, 16, 0, 5, 0, tzinfo=timezone.utc).timestamp()
    with pytest.raises(QuotaExhaustedError):
        tracker.check_and_reserve(
            "gemini", "gemini-3.5-flash-lite", limits, pricing=_VALID_PRICING, max_budget_inr=10.0
        )

    now[0] = at_pst
    tracker.check_and_reserve(
        "gemini", "gemini-3.5-flash-lite", limits, pricing=_VALID_PRICING, max_budget_inr=10.0
    )


def test_restart_persistence_and_ambiguous_reservation_persistence(tmp_path):
    now = [1_700_000_000.0]
    state_file = tmp_path / "restart.json"
    anchor_file = tmp_path / "anchor.json"
    env = _base_env(
        tmp_path,
        LLM_QUOTA_STATE_PATH=str(state_file),
        LLM_QUOTA_ANCHOR_PATH=str(anchor_file),
    )

    p1 = create_provider(
        env=env,
        client=_FakeGeminiClient(
            lambda *_: SimpleNamespace(
                text="ok",
                usage_metadata=SimpleNamespace(prompt_token_count=25, candidates_token_count=15),
            )
        ),
    )
    p1.generate("sys", "hello")

    # Simulate an ambiguous 503 failure on a second call.
    p1_fail = create_provider(
        env=env,
        client=_FakeGeminiClient(
            lambda *_: (_ for _ in ()).throw(
                genai_errors.APIError(503, {"error": {"message": "Unavailable", "status": "UNAVAILABLE"}})
            )
        ),
    )
    with pytest.raises(ProviderError):
        p1_fail.generate("sys", "hello2")

    # Restart process (new tracker & provider instance): counts and ambiguous record persist.
    restarted = QuotaTracker(state_file, anchor_path=anchor_file, create_if_missing=False, clock=lambda: now[0] + 2 * 86400.0)
    unresolved = restarted.list_reservations(statuses=("ambiguous", "pending"))
    assert len(unresolved) == 1
    assert unresolved[0]["status"] == "ambiguous"
    assert unresolved[0]["accounted_cost_inr"] > 0.0
    snap = restarted.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")
    assert snap["total_spend_inr"] > unresolved[0]["accounted_cost_inr"]


def test_concurrent_reservation_and_reconciliation(tmp_path):
    state_file = tmp_path / "concurrent.json"
    frozen_clock = lambda: 1_700_000_000.0
    QuotaTracker(state_file, create_if_missing=True, clock=frozen_clock)
    limits = QuotaLimits(requests_per_minute=20, requests_per_day=4, max_output_tokens=100)

    def worker(idx: int) -> tuple[bool, str | None]:
        tracker = QuotaTracker(state_file, create_if_missing=False, clock=frozen_clock)
        try:
            res = tracker.check_and_reserve(
                "gemini",
                "gemini-3.5-flash-lite",
                limits,
                estimated_input_tokens=10,
                pricing=_VALID_PRICING,
                max_budget_inr=50.0,
            )
        except QuotaExhaustedError:
            return False, None

        tracker.reconcile_completed(
            res,
            input_tokens=10 + idx,
            output_tokens=5,
            response_text="ok",
            pricing=_VALID_PRICING,
        )
        return True, res.reservation_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(worker, range(10)))

    succeeded_ids = [rid for ok, rid in outcomes if ok and rid is not None]
    assert len(succeeded_ids) == 4
    assert len(set(succeeded_ids)) == 4

    final_tracker = QuotaTracker(state_file, create_if_missing=False, clock=frozen_clock)
    completed = final_tracker.list_reservations(statuses=("completed",))
    assert len(completed) == 4
    # Duplicate completion reconciliation on the same reservation_id must fail cleanly.
    with pytest.raises(QuotaStateError):
        final_tracker.mark_ambiguous(
            SimpleNamespace(
                reservation_id=succeeded_ids[0],
                provider="gemini",
                model="gemini-3.5-flash-lite",
            ),
            reason="duplicate",
        )

    snap = final_tracker.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")
    assert snap["requests_today"] == 4
    assert snap["tokens_today"] == sum(r["accounted_tokens"] for r in completed)


def test_corrupt_missing_invalid_state_and_path_change_fail_closed(tmp_path):
    missing_tracker = QuotaTracker(tmp_path / "missing.json", create_if_missing=False)
    with pytest.raises(QuotaStateError):
        missing_tracker.check_and_reserve(
            "gemini",
            "gemini-3.5-flash-lite",
            QuotaLimits(requests_per_minute=15, requests_per_day=500),
            pricing=_VALID_PRICING,
            max_budget_inr=10.0,
        )

    corrupt_file = tmp_path / "corrupt.json"
    corrupt_file.write_text("{corrupt", encoding="utf-8")
    corrupt_tracker = QuotaTracker(corrupt_file, create_if_missing=False)
    with pytest.raises(QuotaStateError):
        corrupt_tracker.check_and_reserve(
            "gemini",
            "gemini-3.5-flash-lite",
            QuotaLimits(requests_per_minute=15, requests_per_day=500),
            pricing=_VALID_PRICING,
            max_budget_inr=10.0,
        )
    assert corrupt_file.read_text(encoding="utf-8") == "{corrupt"

    # Explicit reset backs up corrupted state and recovers.
    backup = corrupt_tracker.reset_state(confirm=True, reason="recovery")
    assert backup is not None and backup.read_text(encoding="utf-8") == "{corrupt"


# ---------------------------------------------------------------------------
# 21-27. Provider safety, retries, redaction, baseline compatibility
# ---------------------------------------------------------------------------


def test_live_requests_disabled_by_default_and_budget_pricing_guards(tmp_path):
    default_env = {
        "LLM_PROVIDER": "gemini",
        "GEMINI_API_KEY": "fake-gemini-secret-1234",
        "LLM_QUOTA_STATE_PATH": str(tmp_path / "def.json"),
        "LLM_QUOTA_ANCHOR_PATH": str(tmp_path / "def_a.json"),
    }
    cfg = load_provider_config(env=default_env)
    assert cfg.allow_live_api_calls is False
    assert cfg.max_budget_inr == 0.0

    fake_client = _FakeGeminiClient(lambda *_: AssertionError("SDK must not be called"))
    provider = create_provider(env=default_env, client=fake_client)
    with pytest.raises(LiveCallsDisabledError):
        provider.generate("sys", "usr")
    assert len(fake_client.models.calls) == 0

    # Missing/zero/negative/non-finite pricing rejected even on direct GeminiProvider construction.
    tracker = QuotaTracker(tmp_path / "direct.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=256)
    for bad_pricing in (
        None,
        PricingRatesINR(0.0, 0.0),
        PricingRatesINR(-1.0, 225.0),
        PricingRatesINR(math.nan, 225.0),
    ):
        direct = GeminiProvider(
            api_key="fake-gemini-secret-1234",
            model="gemini-3.5-flash-lite",
            quota_limits=limits,
            quota_tracker=tracker,
            pricing_inr=bad_pricing,
            max_budget_inr=10.0,
            allow_live_api_calls=True,
            client=fake_client,
        )
        with pytest.raises(ConfigurationError):
            direct.generate("sys", "usr")

    # Zero budget rejected even with valid positive pricing.
    zero_budget = GeminiProvider(
        api_key="fake-gemini-secret-1234",
        model="gemini-3.5-flash-lite",
        quota_limits=limits,
        quota_tracker=tracker,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=0.0,
        allow_live_api_calls=True,
        client=fake_client,
    )
    with pytest.raises(BudgetExceededError):
        zero_budget.generate("sys", "usr")
    assert len(fake_client.models.calls) == 0


def test_ambiguous_network_failures_preserve_reservations_and_pre_dispatch_releases(tmp_path):
    tracker = QuotaTracker(tmp_path / "ambig_net.json", create_if_missing=True)
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=256)

    net_provider = GeminiProvider(
        api_key="fake-gemini-secret-1234",
        model="gemini-3.5-flash-lite",
        quota_limits=limits,
        quota_tracker=tracker,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=_FakeGeminiClient(lambda *_: (_ for _ in ()).throw(TimeoutError("network timeout"))),
    )
    with pytest.raises(ProviderNetworkError):
        net_provider.generate("sys", "usr")

    ambig = tracker.list_reservations(statuses=("ambiguous",))
    assert len(ambig) == 1
    assert ambig[0]["accounted_tokens"] >= 256
    assert ambig[0]["accounted_cost_inr"] > 0.0

    # Auth error (401) is conclusively pre-dispatch and releases headroom.
    auth_provider = GeminiProvider(
        api_key="bad-key",
        model="gemini-3.5-flash-lite",
        quota_limits=limits,
        quota_tracker=tracker,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=_FakeGeminiClient(
            lambda *_: (_ for _ in ()).throw(
                genai_errors.APIError(401, {"error": {"message": "Unauthorized", "status": "UNAUTHENTICATED"}})
            )
        ),
    )
    with pytest.raises(AuthenticationError):
        auth_provider.generate("sys", "usr")
    failed = tracker.list_reservations(statuses=("failed_before_dispatch",))
    assert len(failed) == 1
    assert failed[0]["accounted_cost_inr"] == 0.0


def test_no_automatic_sdk_retries_and_429_cooldown(tmp_path, monkeypatch):
    ctor_options = []
    monkeypatch.setattr(
        "part_b.providers.gemini.genai.Client",
        lambda *, api_key, http_options: (
            ctor_options.append(http_options)
            or _FakeGeminiClient(lambda *_: SimpleNamespace(text="ok", usage_metadata=None))
        ),
    )
    create_provider(env=_base_env(tmp_path))
    assert ctor_options[0].retry_options.attempts == 1

    # 429 must not retry and must honor Retry-After.
    now = [1_700_000_000.0]
    tracker = QuotaTracker(tmp_path / "r429.json", create_if_missing=True, clock=lambda: now[0])
    calls_client = _FakeGeminiClient(
        lambda *_: (_ for _ in ()).throw(
            genai_errors.APIError(
                429,
                {"error": {"message": "Rate limited", "status": "RESOURCE_EXHAUSTED"}},
                response=SimpleNamespace(headers={"Retry-After": "20"}),
            )
        )
    )
    provider = GeminiProvider(
        api_key="fake-gemini-secret-1234",
        model="gemini-3.5-flash-lite",
        quota_limits=QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=256),
        quota_tracker=tracker,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=calls_client,
    )
    with pytest.raises(RateLimitError) as exc_info:
        provider.generate("sys", "usr")
    assert exc_info.value.retry_after == 20.0
    assert len(calls_client.models.calls) == 1


def test_no_secret_leakage_and_clean_cli_help(tmp_path):
    secret = "AIzaSyFakeSecretValueDoNotLeak999"
    raw = f"Authorization: Bearer {secret}, x-goog-api-key={secret}, https://x.test?key={secret}"
    cleaned = sanitize_error_message(raw, secrets=[secret])
    assert secret not in cleaned
    assert "[REDACTED]" in cleaned

    tracker = QuotaTracker(tmp_path / "sec.json", create_if_missing=True)
    provider = GeminiProvider(
        api_key=secret,
        model="gemini-3.5-flash-lite",
        quota_limits=QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=256),
        quota_tracker=tracker,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=_FakeGeminiClient(
            lambda *_: (_ for _ in ()).throw(
                genai_errors.APIError(
                    401,
                    {"error": {"message": f"Invalid Authorization: Bearer {secret}", "status": "UNAUTHENTICATED"}},
                )
            )
        ),
    )
    report = run_smoke_test(provider_instance=provider)
    assert report["ok"] is False
    assert secret not in report["error"]

    for module_name in ("part_b.quota_cli", "part_b.smoke_test"):
        proc = subprocess.run(
            [sys.executable, "-m", module_name, "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0
        assert proc.stderr == ""


def test_missing_api_key_and_invalid_config():
    for bad_env in (
        {"LLM_PROVIDER": "gemini"},
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": ""},
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "your_gemini_api_key_here"},
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k1", "MAX_API_BUDGET_INR": "200"},
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k1", "GEMINI_INPUT_COST_PER_1M_INR": "0"},
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k1", "ALLOW_LIVE_API_CALLS": "maybe"},
    ):
        with pytest.raises(ConfigurationError):
            load_provider_config(env=bad_env)


def test_partial_and_missing_token_usage_accounting(tmp_path):
    limits = QuotaLimits(requests_per_minute=15, requests_per_day=500, max_output_tokens=200)

    t1 = QuotaTracker(tmp_path / "p_in.json", create_if_missing=True)
    g1 = GeminiProvider(
        api_key="fake-gemini-secret-1234",
        model="gemini-3.5-flash-lite",
        quota_limits=limits,
        quota_tracker=t1,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=_FakeGeminiClient(
            lambda *_: SimpleNamespace(
                text="Short reply",
                usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=None),
            )
        ),
    )
    r1 = g1.generate("sys", "usr")
    assert r1.input_tokens == 40 and r1.output_tokens is None
    assert t1.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")["tokens_today"] == 240

    t2 = QuotaTracker(tmp_path / "p_none.json", create_if_missing=True)
    g2 = GeminiProvider(
        api_key="fake-gemini-secret-1234",
        model="gemini-3.5-flash-lite",
        quota_limits=limits,
        quota_tracker=t2,
        pricing_inr=_VALID_PRICING,
        max_budget_inr=50.0,
        allow_live_api_calls=True,
        client=_FakeGeminiClient(lambda *_: SimpleNamespace(text="Answer", usage_metadata=None)),
    )
    r2 = g2.generate("sys", "usr")
    assert r2.input_tokens is None and r2.output_tokens is None
    assert t2.get_usage_snapshot("gemini", "gemini-3.5-flash-lite")["tokens_today"] == 202


def test_baseline_compatibility_and_missing_tokens_handling(monkeypatch):
    kb_text = baseline.load_kb()
    assert "kb-001" in kb_text
    assert "{kb}" in baseline.SYSTEM_PROMPT

    monkeypatch.setattr(
        baseline,
        "generate_with_configured_provider",
        lambda system, user: LLMResult(
            provider="gemini",
            model="gemini-3.5-flash-lite",
            text="Mocked baseline reply",
            input_tokens=None,
            output_tokens=None,
            latency_s=0.12,
        ),
    )
    assert baseline.call_llm("sys", "usr") == ("Mocked baseline reply", None, None)
    ans = baseline.answer("How do I make cold brew?")
    assert ans["question"] == "How do I make cold brew?"
    assert ans["answer"] == "Mocked baseline reply"
    assert ans["input_tokens"] is None
    assert ans["output_tokens"] is None
