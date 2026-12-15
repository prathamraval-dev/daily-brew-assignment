# Reconstructed Milestone Summary — Phase 1 Task 6 (Baseline Integration & Offline Evaluation)

> **Log Type:** Reconstructed milestone summary (based directly on `eval/run_eval.py`, `eval/offline_comparison.json`, `eval/evaluation_report.md`, `tests/test_eval.py`, `PROJECT_STATUS.md`, and Part B commit `0478f0f`).

**Date:** 2026-12-15
**Scope:** Phase 1 – Task 6 (`eval/run_eval.py`, `eval/offline_comparison.json`, `eval/evaluation_report.md`, `tests/test_eval.py`)
**Zero-Spend Status:** `live_api_calls_executed = 0`, `api_spend_inr = 0.0` (`ALLOW_LIVE_API_CALLS=false`).

## Implemented Milestones

1. **Baseline & Optimized Integration (`eval/run_eval.py`):**
   - Integrated unmodified `part_b/baseline.py` (`baseline.answer()` via temporary `_patched_baseline_call_llm` context manager) with `BrewBuddyAssistant` across all 15 official questions from `eval/questions.txt`.
   - Enforced strict separation between `[MEASURED]`, `[ESTIMATE]`, `[MOCKED]`, and `[UNAVAILABLE]` metrics so offline mock lengths or response times are never presented as live Gemini metrics.
2. **Evaluated Criteria & Refinement (`eval/run_eval.py`, `tests/test_eval.py`):**
   - Applied symmetric `eval/expected.md` checks (`evaluate_answer_against_criteria`) across both `grounded_mock_suite` (`15/15` parity) and `adversarial_drift_mock_suite` (`10/15` baseline vs. `15/15` optimized).
   - Tightened Q3, Q4, Q7, Q8, and Q11 checks using directional relationship patterns so factually inverted answers are rejected symmetrically, and clarified `local_non_provider_elapsed_overhead_ms` metric naming.
3. **Generated Deliverables & Checkpoint Commit (`0478f0f`):**
   - Generated `eval/offline_comparison.json` and `eval/evaluation_report.md`:
     - Measured: provider calls `15 -> 14`, avg KB entries `19.0 -> 1.33`, avg prompt chars `5141.27 -> 1658.2` (`-67.75%`), retrieval hits `15/15`, local non-provider elapsed overhead `0.49 ms -> 0.17 ms`.
     - Estimated (`ceil(chars/4)` and `₹27/1M` input reference): avg est. input tokens `1286.0 -> 415.07` (`-67.72%`), est. input cost/1,000 Qs `₹34.7220 -> ₹11.2069`.
     - Unavailable (`None`): actual input/output tokens, estimated output tokens, API latency, real Gemini accuracy/15, actual total cost.
   - Pre-commit formatting cleanup resolved 6 staged whitespace findings; consolidated Part B checkpoint (`38` files, **216 passed, 0 failed, 0 skipped**) committed at `0478f0f` and pushed to `origin/main`.
