"""Single-request smoke test mechanism for verifying Gemini independently."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from part_b.providers.base import LLMResult, ProviderError, sanitize_error_message
from part_b.providers.factory import create_provider

DEFAULT_SMOKE_SYSTEM = (
    "You are Brew Buddy, the assistant for Daily Brew coffee. "
    "Answer concisely in one sentence using only this fact: "
    "Keep Daily Brew cold brew refrigerated at 2–6°C and finish within 7 days after opening."
)
DEFAULT_SMOKE_USER = "How should I store opened Daily Brew cold brew?"


def run_smoke_test(
    provider_name: str | None = None,
    *,
    system: str = DEFAULT_SMOKE_SYSTEM,
    user: str = DEFAULT_SMOKE_USER,
    provider_instance: Any | None = None,
) -> dict[str, Any]:
    """Execute one short fictional Daily Brew prompt and return sanitized telemetry."""
    try:
        provider = provider_instance or create_provider(provider_name=provider_name)
        result = provider.generate(system=system, user=user)
    except ProviderError as exc:
        return {
            "ok": False,
            "status": exc.error_type,
            "provider": exc.provider or provider_name or "unknown",
            "status_code": exc.status_code,
            "retry_after": exc.retry_after,
            "error": sanitize_error_message(exc.message),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "unexpected_error",
            "provider": provider_name or "unknown",
            "status_code": None,
            "retry_after": None,
            "error": sanitize_error_message(str(exc)),
        }

    if not isinstance(result, LLMResult):
        return {
            "ok": False,
            "status": "invalid_response_format",
            "provider": getattr(provider, "provider_name", provider_name or "unknown"),
            "error": f"Expected LLMResult, got {type(result).__name__}.",
        }

    return {
        "ok": True,
        "status": "success",
        "provider": result.provider,
        "model": result.model,
        "latency_s": result.latency_s,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "response_preview": result.text[:200],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a single-prompt smoke test for Google Gemini."
    )
    parser.add_argument(
        "--provider",
        choices=("gemini",),
        default=None,
        help="Optional provider selector (only 'gemini' is permitted).",
    )
    args = parser.parse_args(argv)
    report = run_smoke_test(provider_name=args.provider)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
