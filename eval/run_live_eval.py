"""Live Gemini API benchmark runner for Part B Step 5 (Baseline vs. BrewBuddyAssistant).

Executes the 15 official benchmark questions in eval/questions.txt sequentially
against Baseline (15 live requests) and BrewBuddyAssistant (expected 14 live
requests, skipping Q11 offline), enforcing strict RPM pacing, a hard request cap
(max 29 live requests), zero retries on failure, and fail-fast quota protection.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval.run_eval import (
    DEFAULT_EXPECTED_PATH,
    DEFAULT_QUESTIONS_PATH,
    _patched_baseline_call_llm,
    evaluate_answer_against_criteria,
    load_questions,
)
from part_b import baseline
from part_b.assistant import BrewBuddyAssistant
from part_b.providers.base import LLMProvider, LLMResult, ProviderError, sanitize_error_message
from part_b.providers.config import DEFAULT_PRICING_INR, ProviderConfig, load_provider_config
from part_b.providers.factory import create_provider
from part_b.retrieval import DEFAULT_KB_PATH, KeywordRetriever

DEFAULT_LIVE_JSON_PATH = Path("eval/live_comparison.json")
HARD_MAX_LIVE_REQUESTS = 29


class _PacedRecordingProvider(LLMProvider):
    """Wraps the real GeminiProvider with RPM pacing, hard call cap, and metric logging."""

    provider_name = "gemini"

    def __init__(
        self,
        inner: LLMProvider,
        *,
        min_interval_s: float,
        max_requests: int = HARD_MAX_LIVE_REQUESTS,
    ) -> None:
        super().__init__(model=inner.model)
        self._inner = inner
        self._min_interval_s = max(0.0, min_interval_s)
        self._max_requests = max_requests
        self._last_call_monotonic: float | None = None
        self.live_requests_made = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.call_history: list[dict[str, Any]] = []
        self._current_call: dict[str, Any] | None = None

    def begin_question(self) -> None:
        self._current_call = None

    def pop_last_call(self) -> dict[str, Any] | None:
        call = self._current_call
        self._current_call = None
        return call

    def generate(self, system: str, user: str) -> LLMResult:
        if self.live_requests_made >= self._max_requests:
            raise RuntimeError(
                f"Hard benchmark cap reached ({self._max_requests} live requests)."
            )

        if self._last_call_monotonic is not None and self._min_interval_s > 0.0:
            elapsed = time.monotonic() - self._last_call_monotonic
            remaining = self._min_interval_s - elapsed
            if remaining > 0.0:
                time.sleep(remaining)

        self.live_requests_made += 1
        self._last_call_monotonic = time.monotonic()

        try:
            result = self._inner.generate(system=system, user=user)
        except Exception as exc:
            self.failed_requests += 1
            record = {
                "request_index": self.live_requests_made,
                "provider_called": True,
                "success": False,
                "model": self.model,
                "error_type": type(exc).__name__,
                "error_message": sanitize_error_message(str(exc)),
                "input_tokens": None,
                "output_tokens": None,
                "total_tokens": None,
                "latency_s": None,
            }
            self._current_call = record
            self.call_history.append(record)
            raise

        self.successful_requests += 1
        total_tokens = (
            result.input_tokens + result.output_tokens
            if result.input_tokens is not None and result.output_tokens is not None
            else None
        )
        record = {
            "request_index": self.live_requests_made,
            "provider_called": True,
            "success": True,
            "model": result.model,
            "error_type": None,
            "error_message": None,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "total_tokens": total_tokens,
            "latency_s": result.latency_s,
        }
        self._current_call = record
        self.call_history.append(record)
        return result


def _safe_mean(values: list[float | int]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _summarize_approach(rows: list[dict[str, Any]], *, pricing_inr_cfg: Mapping[str, Any]) -> dict[str, Any]:
    called_rows = [r for r in rows if r["provider_called"]]
    successful_rows = [r for r in called_rows if r["success"]]
    failed_rows = [r for r in called_rows if not r["success"]]

    in_tokens = [r["input_tokens"] for r in successful_rows if r["input_tokens"] is not None]
    out_tokens = [r["output_tokens"] for r in successful_rows if r["output_tokens"] is not None]
    tot_tokens = [r["total_tokens"] for r in successful_rows if r["total_tokens"] is not None]
    latencies = [r["latency_s"] for r in successful_rows if r["latency_s"] is not None]

    # Per-question average across all 15 questions (including skipped Q11 as 0 tokens / 0 latency for total cost view)
    # AND per-API-call average across successful live requests.
    total_in = sum(in_tokens)
    total_out = sum(out_tokens)
    total_tok = sum(tot_tokens)

    n_questions = len(rows) or 1
    avg_in_per_question = round(total_in / n_questions, 2) if successful_rows else None
    avg_out_per_question = round(total_out / n_questions, 2) if successful_rows else None
    avg_tot_per_question = round(total_tok / n_questions, 2) if successful_rows else None
    avg_latency_per_question = (
        round(sum(latencies) / n_questions, 3) if successful_rows else None
    )

    avg_in_per_call = _safe_mean(in_tokens)
    avg_out_per_call = _safe_mean(out_tokens)
    avg_tot_per_call = _safe_mean(tot_tokens)
    avg_latency_per_call = (
        round(sum(latencies) / len(latencies), 3) if latencies else None
    )

    # Published reference PAYG cost/1,000 Qs using actual token averages vs INR 0.00 Free Tier actual spend
    in_rate = float(pricing_inr_cfg["input_per_1m_inr"])
    out_rate = float(pricing_inr_cfg["output_per_1m_inr"])
    payg_equiv_per_1000_inr = (
        round(
            (avg_in_per_question * 1000 / 1_000_000) * in_rate
            + (avg_out_per_question * 1000 / 1_000_000) * out_rate,
            4,
        )
        if avg_in_per_question is not None and avg_out_per_question is not None
        else None
    )

    return {
        "questions_total": len(rows),
        "provider_calls_attempted": len(called_rows),
        "provider_calls_skipped_offline": len(rows) - len(called_rows),
        "successful_requests": len(successful_rows),
        "failed_requests": len(failed_rows),
        "total_input_tokens": total_in if in_tokens else None,
        "total_output_tokens": total_out if out_tokens else None,
        "total_tokens": total_tok if tot_tokens else None,
        "avg_input_tokens_per_question": avg_in_per_question,
        "avg_output_tokens_per_question": avg_out_per_question,
        "avg_total_tokens_per_question": avg_tot_per_question,
        "avg_latency_s_per_question": avg_latency_per_question,
        "avg_input_tokens_per_call": avg_in_per_call,
        "avg_output_tokens_per_call": avg_out_per_call,
        "avg_total_tokens_per_call": avg_tot_per_call,
        "avg_latency_s_per_call": avg_latency_per_call,
        "payg_reference_cost_per_1000_questions_inr": payg_equiv_per_1000_inr,
        "provider_reported_billed_cost_inr": "Unavailable from API response (Free Tier verified in Google AI Studio)",
        "rule_check_passed": sum(1 for r in rows if r["rule_check_passed"]),
    }


def run_live_evaluation(
    *,
    questions_path: Path = DEFAULT_QUESTIONS_PATH,
    kb_path: Path = DEFAULT_KB_PATH,
    out_path: Path = DEFAULT_LIVE_JSON_PATH,
    min_interval_s: float | None = None,
    resume: bool = False,
) -> dict[str, Any]:
    """Run Baseline and BrewBuddyAssistant sequentially against the live Gemini API."""
    cfg: ProviderConfig = load_provider_config()
    if not cfg.allow_live_api_calls:
        raise RuntimeError("ALLOW_LIVE_API_CALLS must be true before running live evaluation.")

    rpm = cfg.quota_limits.requests_per_minute
    pacing_s = (
        min_interval_s
        if min_interval_s is not None
        else (max(5.0, 60.0 / rpm + 1.0) if rpm > 0 else 5.0)
    )

    prior_baseline_ok: dict[str, dict[str, Any]] = {}
    prior_optimized_ok: dict[str, dict[str, Any]] = {}
    prior_requests_attempted = 0
    prior_successful_requests = 0
    prior_failed_requests = 0
    prior_errors: list[dict[str, Any]] = []

    if resume and out_path.is_file():
        prev = json.loads(out_path.read_text(encoding="utf-8"))
        prior_requests_attempted = int(prev.get("total_live_requests_executed") or 0)
        prior_successful_requests = int(prev.get("total_successful_requests") or 0)
        prior_failed_requests = int(prev.get("total_failed_requests") or 0)
        prior_errors = list(prev.get("failed_request_events") or [])
        for r in prev.get("baseline_results", []):
            if r.get("success"):
                prior_baseline_ok[r["question_id"]] = r
        for r in prev.get("optimized_results", []):
            if r.get("success"):
                prior_optimized_ok[r["question_id"]] = r

    real_provider = create_provider()
    recorder = _PacedRecordingProvider(
        real_provider,
        min_interval_s=pacing_s,
        max_requests=HARD_MAX_LIVE_REQUESTS,
    )

    questions = load_questions(questions_path)
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(kb_path=kb_path),
        provider=recorder,
    )

    baseline_rows: list[dict[str, Any]] = []
    optimized_rows: list[dict[str, Any]] = []
    aborted_reason: str | None = None

    print(
        f"Starting live Gemini evaluation: model={cfg.model}, rpm_limit={rpm}, "
        f"pacing={pacing_s:.2f}s, budget_guard_inr={cfg.max_budget_inr:.2f}"
    )

    # 1. Baseline (all 15 questions)
    with _patched_baseline_call_llm(recorder):
        for idx, question in enumerate(questions, start=1):
            qid = f"Q{idx}"
            if qid in prior_baseline_ok:
                baseline_rows.append(prior_baseline_ok[qid])
                print(f"[Baseline {qid}/15] RESUMED_FROM_SAVED OK")
                continue
            recorder.begin_question()
            try:
                res = baseline.answer(question)
                call_meta = recorder.pop_last_call() or {}
                crit = evaluate_answer_against_criteria(idx, res["answer"])
                baseline_rows.append(
                    {
                        "question_id": qid,
                        "question": question,
                        "provider_called": True,
                        "success": True,
                        "model": call_meta.get("model", cfg.model),
                        "input_tokens": res["input_tokens"],
                        "output_tokens": res["output_tokens"],
                        "total_tokens": call_meta.get("total_tokens"),
                        "latency_s": call_meta.get("latency_s", res["latency_s"]),
                        "wrapper_elapsed_s": res["latency_s"],
                        "answer": res["answer"],
                        "rule_check_passed": crit.passed,
                        "rule_check_failures": list(crit.failures),
                        "error_type": None,
                        "error_message": None,
                    }
                )
                print(
                    f"[Baseline {qid}/15] OK model={call_meta.get('model')} "
                    f"in={res['input_tokens']} out={res['output_tokens']} "
                    f"lat={call_meta.get('latency_s')}s"
                )
            except Exception as exc:
                call_meta = recorder.pop_last_call() or {}
                aborted_reason = f"Baseline {qid} stopped on {type(exc).__name__}: {sanitize_error_message(str(exc))}"
                baseline_rows.append(
                    {
                        "question_id": qid,
                        "question": question,
                        "provider_called": True,
                        "success": False,
                        "model": call_meta.get("model", cfg.model),
                        "input_tokens": None,
                        "output_tokens": None,
                        "total_tokens": None,
                        "latency_s": None,
                        "wrapper_elapsed_s": None,
                        "answer": "",
                        "rule_check_passed": False,
                        "rule_check_failures": [aborted_reason],
                        "error_type": type(exc).__name__,
                        "error_message": sanitize_error_message(str(exc)),
                    }
                )
                print(f"[Baseline {qid}/15] STOPPED: {aborted_reason}")
                break

    # 2. Optimized BrewBuddyAssistant (15 questions; Q11 handled offline without API call)
    if aborted_reason is None:
        for idx, question in enumerate(questions, start=1):
            qid = f"Q{idx}"
            if qid in prior_optimized_ok:
                optimized_rows.append(prior_optimized_ok[qid])
                print(f"[Optimized {qid}/15] RESUMED_FROM_SAVED OK")
                continue
            recorder.begin_question()
            start_opt = time.perf_counter()
            try:
                res = assistant.answer(question)
                elapsed_opt = round(time.perf_counter() - start_opt, 3)
                call_meta = recorder.pop_last_call()
                provider_called = call_meta is not None
                crit = evaluate_answer_against_criteria(idx, res.answer)
                optimized_rows.append(
                    {
                        "question_id": qid,
                        "question": question,
                        "provider_called": provider_called,
                        "used_fallback": res.used_fallback,
                        "retrieved_ids": list(res.retrieved_ids),
                        "success": True,
                        "model": res.model,
                        "input_tokens": res.input_tokens,
                        "output_tokens": res.output_tokens,
                        "total_tokens": (
                            res.input_tokens + res.output_tokens
                            if res.input_tokens is not None and res.output_tokens is not None
                            else None
                        ),
                        "latency_s": res.latency_s if provider_called else 0.0,
                        "end_to_end_elapsed_s": elapsed_opt,
                        "answer": res.answer,
                        "rule_check_passed": crit.passed,
                        "rule_check_failures": list(crit.failures),
                        "error_type": None,
                        "error_message": None,
                    }
                )
                if provider_called:
                    print(
                        f"[Optimized {qid}/15] OK model={res.model} "
                        f"in={res.input_tokens} out={res.output_tokens} "
                        f"lat={res.latency_s}s fallback={res.used_fallback}"
                    )
                else:
                    print(
                        f"[Optimized {qid}/15] SKIPPED_OFFLINE fallback=True "
                        f"elapsed={elapsed_opt}s"
                    )
            except Exception as exc:
                call_meta = recorder.pop_last_call() or {}
                aborted_reason = f"Optimized {qid} stopped on {type(exc).__name__}: {sanitize_error_message(str(exc))}"
                optimized_rows.append(
                    {
                        "question_id": qid,
                        "question": question,
                        "provider_called": bool(call_meta),
                        "used_fallback": False,
                        "retrieved_ids": [],
                        "success": False,
                        "model": call_meta.get("model", cfg.model),
                        "input_tokens": None,
                        "output_tokens": None,
                        "total_tokens": None,
                        "latency_s": None,
                        "end_to_end_elapsed_s": None,
                        "answer": "",
                        "rule_check_passed": False,
                        "rule_check_failures": [aborted_reason],
                        "error_type": type(exc).__name__,
                        "error_message": sanitize_error_message(str(exc)),
                    }
                )
                print(f"[Optimized {qid}/15] STOPPED: {aborted_reason}")
                break

    pricing_dict = {
        "input_per_1m_inr": cfg.pricing_inr.input_per_1m_inr,
        "output_per_1m_inr": cfg.pricing_inr.output_per_1m_inr,
    }
    quota_snapshot: dict[str, Any] = {}
    if cfg.quota_state_path.is_file():
        quota_snapshot = json.loads(cfg.quota_state_path.read_text(encoding="utf-8"))

    total_requests = prior_requests_attempted + recorder.live_requests_made
    total_ok = prior_successful_requests + recorder.successful_requests
    total_fail = prior_failed_requests + recorder.failed_requests

    payload: dict[str, Any] = {
        "evaluation_mode": "live_gemini_free_tier",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "provider": cfg.provider,
        "model": cfg.model,
        "api_tier_user_verified": "Free Tier (verified in Google AI Studio by user; provider API does not expose billing endpoint)",
        "pricing_reference_inr": pricing_dict,
        "local_budget_guard_inr": cfg.max_budget_inr,
        "total_live_requests_executed": total_requests,
        "total_successful_requests": total_ok,
        "total_failed_requests": total_fail,
        "failed_request_events": prior_errors
        + [
            {
                "request_index": prior_requests_attempted + c["request_index"],
                "error_type": c["error_type"],
                "error_message": c["error_message"],
            }
            for c in recorder.call_history
            if not c["success"]
        ],
        "aborted_reason": aborted_reason,
        "quota_tracker_estimated_spend_inr": quota_snapshot.get("total_spend_inr"),
        "provider_reported_billed_cost_inr": "Unavailable from Gemini API response (Free Tier verified in Google AI Studio)",
        "baseline_summary": _summarize_approach(baseline_rows, pricing_inr_cfg=pricing_dict),
        "optimized_summary": _summarize_approach(optimized_rows, pricing_inr_cfg=pricing_dict),
        "baseline_results": baseline_rows,
        "optimized_results": optimized_rows,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m eval.run_live_eval",
        description="Run live Gemini evaluation (Baseline vs. BrewBuddyAssistant).",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_LIVE_JSON_PATH)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse already-succeeded question rows from --out and continue remaining questions.",
    )
    args = parser.parse_args()
    result = run_live_evaluation(out_path=args.out, resume=args.resume)
    print(
        f"Saved live evaluation to {args.out}: "
        f"requests={result['total_live_requests_executed']} "
        f"(ok={result['total_successful_requests']}, fail={result['total_failed_requests']}), "
        f"aborted={result['aborted_reason']!r}"
    )
    return 1 if result["aborted_reason"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
