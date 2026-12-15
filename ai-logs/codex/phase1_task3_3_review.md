# Codex Independent Review — Phase 1 Task 3.3

**Date:** 2026-12-14
**Verdict:** **PASS WITH WARNINGS** — the major provider safety and accounting findings from Tasks 3.1 and 3.2 are resolved in the inspected active code. Two non-blocking documentation/scope-evidence caveats remain.

## Scope and method

- Read `AGENTS.md`, `PROJECT_STATUS.md`, `DECISIONS.md`, `README.md`, `.env.example`, both prior Codex reviews, both requested Antigravity logs, `requirements.txt`, every file under `part_b/providers/`, `part_b/smoke_test.py`, `part_b/quota_cli.py`, `part_b/baseline.py`, and `tests/test_providers.py`.
- Did **not** inspect `.env` or any credentials. Scanned the requested docs and AI logs for token-shaped strings without printing values; none were found.
- Ran `.venv\Scripts\python.exe -m pytest -q`: **17 passed, 0 failed, 0 skipped in 2.27s**.
- Ran `.venv\Scripts\python.exe -m part_b.quota_cli --help`; it printed help without a visible RuntimeWarning. The test suite also asserts empty stderr for quota CLI and smoke-test help subprocesses.
- All provider requests in the suite use injected fake clients. No live API call or billing action occurred.
- Ran targeted, non-network adversarial checks using temporary quota-state files and fake clients. These did not edit repository source, tests, or configuration.

## Critical issues

None found.

## Major issues

None found in the active Gemini request, quota, or reservation-resolution paths. The direct-constructor bypass and the Task 3.2 manual-resolution zero-pricing refund are closed by the inspected code and verified checks below.

## Minor issues and warnings

1. **Budget wording still conflicts across project instructions.** The runtime-facing documentation is candid: `README.md:130-135`, `.env.example:14`, and `PROJECT_STATUS.md:48` state that token and cost calculations are estimates and cannot guarantee zero billing. However, `AGENTS.md` still says total expenditure must be strictly below ₹200, and `DECISIONS.md:43-45` calls this a “hard API spend ceiling” and says the application must reject requests based on projected spend. A character-based token estimate cannot guarantee that provider billing remains below the number. Align the policy wording with the truthful limitation already documented in the README/status: the local code enforces an estimated preflight cap; provider account controls and billing status remain authoritative. This is a documentation inconsistency, not a newly found request-path bypass.

2. **KB/evaluation byte-for-byte preservation is not provable from the current Git baseline.** `git status --short` still reports `kb/knowledge_base.json` modified and `eval/` untracked. The Phase 3.2 review recorded the same pre-existing worktree state; the Task 3.3 Antigravity log does not claim to edit either. I found no evidence of a Task 3.3 change to those files, but there is no tracked Phase 3.2 snapshot or stored content hash that allows a content comparison. Treat “unchanged” as not independently provable from this checkout, rather than inferring it from the phase log.

3. **A test comment mislabels its date.** `tests/test_providers.py:331-336` labels the July PDT boundary test as the spring-forward transition. The assertions do verify the PDT UTC-7 midnight boundary, while the later November case checks the fall transition’s next midnight. Correct the comment or add an actual March transition-boundary assertion when convenient. The implementation’s zone conversion and existing PST/PDT date-boundary assertions passed.

## Findings verified

### Gemini-only provider and model

- `part_b/providers/config.py:13-19` limits `ALLOWED_PROVIDERS` to `("gemini",)` and configures `gemini-3.5-flash-lite`. The model ID appears in Google’s current official model guide and is marked stable: [Gemini 3.5 Flash-Lite model guide](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite).
- `part_b/providers/groq.py` is absent; the active provider package, factory, quota tracker, smoke-test CLI, `.env.example`, and `requirements.txt` contain no Groq adapter/configuration/import. `requirements.txt` contains Flask, pytest, and `google-genai~=3.9.0`; the Groq SDK is absent. The suite independently checks `find_spec("groq") is None`, module absence, provider rejection, and absence from requirements (`tests/test_providers.py:98-122`), and passed.
- The only factory branch constructs `GeminiProvider`; unsupported providers raise `ConfigurationError` (`part_b/providers/factory.py:13-55`). `generate_with_configured_provider` makes one call through that selected instance and contains no fallback (`part_b/providers/factory.py:57-75`).
- Remaining Groq text is limited to historical logs/reviews, a baseline starter docstring listing possible providers, the status description of the removal, and tests that assert Groq is absent. These are not active Groq imports or environment configuration.

### Manual-resolution ledger

- **Confirmed consumed:** `resolve_reservation` keeps the maximum of prior accounted tokens/cost and recalculated actual values; if actual counts are not supplied, it preserves the recorded reservation values. It rejects zero/invalid pricing when repricing and records the final outcome/history (`part_b/providers/quota.py:943-1033`). Tests verify the reservation amount is not reduced, and that `None`, zero, negative, NaN, and infinity rates cannot erase spend (`tests/test_providers.py:128-204`).
- **Confirmed not consumed:** requires `confirm=True` and a non-empty reason; the state transition subtracts this record’s accounted tokens/cost, updates only its matching recent-request ID, and preserves the original estimate plus an audit-history entry (`part_b/providers/quota.py:871-943, 1001-1033`). The test uses a second outstanding reservation and confirms only the selected reservation is released (`tests/test_providers.py:206-255`).
- **Unknown:** sets/keeps status `ambiguous`, records the reason/history, and leaves accounted tokens/cost untouched (`part_b/providers/quota.py:924-941`). A targeted restart check confirmed its persisted record remains ambiguous and retains positive spend.
- **Duplicates/conflicts:** finalizing twice with the same outcome returns the existing record without a second ledger mutation; a conflicting outcome is rejected (`part_b/providers/quota.py:900-917`). A targeted eight-thread same-outcome resolution produced one history entry. A targeted race between `confirmed_consumed` and `confirmed_not_consumed` produced one winner, rejected the conflict, and left one persisted history entry.
- **Repeated reconciliation:** completion/release methods require the record to remain `pending`; duplicate transition attempts after finalization are rejected (`part_b/providers/quota.py:734-746, 748-853`).
- **Persistence:** targeted checks reloaded state after manual resolution and confirmed the finalized status and history persisted. The suite separately covers restart persistence for counters and ambiguous reservations (`tests/test_providers.py:365-406`).
- **Actual persisted state:** checks inspected `list_reservations()` and `get_usage_snapshot()` after transitions, not only return messages. The earlier Task 3.2 zero-price “confirmed used” reproducer no longer works: manual confirmed-consumed repricing calls `validate_positive_pricing()` and raises for zero pricing before state is changed (`part_b/providers/quota.py:949-968`).

### Gemini quotas, persistence, and concurrency

- `gemini_day_key()` uses `America/Los_Angeles` (with a standard-library PST/PDT fallback) and local counters reset when that Pacific date changes (`part_b/providers/quota.py:68-111, 466-506`). The mocked test checks a PST midnight, a PDT midnight, the fall transition’s following reset, and that UTC midnight does not reset the quota early (`tests/test_providers.py:324-362`). Google documents Gemini RPD reset at midnight Pacific time: [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).
- Daily counters are persisted in versioned state, and the test recreates the tracker after a simulated restart and rollover. Pending reservations are journaled by UUID before dispatch; network/timeout/provider-5xx outcomes are retained as `ambiguous`, and a process interruption before reconciliation leaves a persisted `pending` record. Rollover does not refund cumulative spend (`part_b/providers/quota.py:212-238, 585-731`; `part_b/providers/gemini.py:101-140, 252-263`).
- State loading validates structure and fails closed on missing/corrupt/mismatched data; writes and state transitions use the thread plus OS file lock (`part_b/providers/quota.py:215-445`). Concurrent reservation/reconciliation assertions verify unique IDs, configured RPD enforcement, and consistent persisted totals (`tests/test_providers.py:408-460`).
- No silent stale-reservation release was found. Only explicit manual resolution or a confirmed pre-dispatch failure changes reserved accounting. Local state/anchor files are still not tamper-proof if both are deliberately removed; this limitation is documented in `PROJECT_STATUS.md:48` and the README.

### Budget guard and dispatch boundary

- The validator requires a `PricingRatesINR` instance with both rates finite and strictly positive, and a finite budget above zero and strictly below ₹200 (`part_b/providers/config.py:64-106`). The same validation runs at direct `GeminiProvider.generate()` and in `QuotaTracker.check_and_reserve()` (`part_b/providers/gemini.py:78-112`; `part_b/providers/quota.py:585-607`).
- `GenerateContentConfig` is constructed **before** reservation creation, then `check_and_reserve()` persists the UUID reservation before `generate_content()` is dispatched (`part_b/providers/gemini.py:95-115`). That fixes the previous local-config-error reservation leak.
- Targeted fake-client checks independently constructed `GeminiProvider` with missing, zero, negative, NaN, and infinite pricing, and with zero, negative, NaN, infinite, and ₹200 budgets. Every case failed before the fake SDK call. A factory-created provider with zero budget also failed before dispatch. A valid low budget allowed one mocked request and rejected the next before dispatch once cumulative projected spend exceeded the budget.
- The ordinary suite tests disabled-by-default behavior, direct-constructor invalid pricing, zero budget, factory selection, and mocked request dispatch (`tests/test_providers.py:497-550`). No live API call was used.
- The local cost cap remains an estimate, not an enforceable provider-side billing ceiling. `README.md:130-135` and `PROJECT_STATUS.md:48` accurately state that limitation; see the documentation wording warning above.

### Failure, retry, credentials, and result handling

- Authentication/model/client errors classified as known pre-inference failures release headroom; 429s retain request/cooldown tracking. Network failures, timeouts, connection resets, 5xx/unrecognized API errors, and unexpected exceptions mark the reservation ambiguous and retain full headroom (`part_b/providers/gemini.py:117-140, 180-263`). Configuration is validated before reservation and the Gemini request config is built before reservation (`part_b/providers/gemini.py:83-104`).
- Gemini SDK retry options use `attempts=1` (`part_b/providers/gemini.py:71-75`). The installed SDK definition says attempts includes the original request and one means no retries; the test checks the constructor receives this setting and that the mocked 429 path dispatches only once (`tests/test_providers.py:596-634`).
- API errors pass through secret sanitization before constructing public exceptions; smoke-test output sanitizes provider and unexpected exceptions (`part_b/providers/base.py:14-28`; `part_b/providers/gemini.py:164-263`; `part_b/smoke_test.py:34-62`). Tests assert a fake bearer/API key is absent from error output (`tests/test_providers.py:636-666`).
- Missing token usage remains `None` in the public `LLMResult`; local quota accounting conservatively retains reserved completion headroom (`part_b/providers/gemini.py:142-161`; `part_b/providers/quota.py:764-777`). Baseline compatibility remains: `call_llm(system, user)` and `answer(question)` are present and retain expected result fields (`part_b/baseline.py:30-48`; `tests/test_providers.py:728-752`).

### Scope

- `part_b/retrieval.py` and `part_b/assistant.py` remain placeholders; no caching implementation was found. `part_c/` has no implementation files. No Part A code was found. The Task 3.3-specific changes described in the Antigravity log and inspected files concern provider removal, quota accounting, tests, and docs only.
- Current Git status has the same pre-existing dirty KB/evaluation indicators described by the Task 3.2 Codex review. The Task 3.3 log does not report touching either dataset. No content-level comparison to a Phase 3.2 snapshot is available, as noted above.

## Tests independently executed

| Check | Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest -q` | **17 passed, 0 failed, 0 skipped; 2.27s** |
| `.venv\Scripts\python.exe -m part_b.quota_cli --help` | Help printed; no visible RuntimeWarning |
| Fake-client direct/factory budget checks | Invalid pricing/budgets and zero-budget factory path blocked before dispatch; second request blocked when projected spend exceeded budget |
| Temporary-file ledger adversarial checks | Consumed, not-consumed, unknown, duplicate, conflicting, concurrent, and restart-persisted outcomes matched expected persisted accounting |

## Final recommendation

**PASS WITH WARNINGS.** The major safety findings from prior reviews are resolved: Gemini is the sole active provider; direct and factory dispatch are budget/pricing guarded; reservations are persisted before dispatch; ambiguous requests are not automatically retried/refunded; and manual resolution is confirmed, audited, and concurrency-safe in the tested cases. Keep live use opt-in and retain the explicit caveat that the local estimated budget cannot guarantee zero provider billing. Reword the hard-ceiling policy documents for consistency, and preserve a tracked snapshot/hash if future reviews must prove KB/evaluation immutability byte-for-byte.
