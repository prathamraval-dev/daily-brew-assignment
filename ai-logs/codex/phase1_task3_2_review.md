# Codex Independent Review — Phase 1 Task 3.2

**Date:** 2026-12-14
**Verdict:** **FAIL** — the direct provider construction bypass and ambiguous-call retention are substantially improved, but the local Groq daily guard can reset early, and manual reconciliation accepts invalid pricing that can erase recorded spend.

## Scope and method

- Read the requested project instructions/status/decisions/README/configuration sample, prior Codex review, Antigravity Task 3.2 log, provider implementation, quota CLI, baseline, and provider tests.
- Read only `.env.example`; did **not** inspect `.env` or credentials.
- Used fake/mock clients and temporary directories only. No live API requests or billing actions were made.
- Ran `.venv\Scripts\python.exe -m pytest -q`: **40 passed, 0 failed, 0 skipped in 2.49s**.
- Ran `.venv\Scripts\python.exe -m part_b.quota_cli --help`: help printed with no visible RuntimeWarning. `test_bearer_redaction_and_clean_cli_help_without_warnings` also asserts zero stderr for the CLI and smoke-test help subprocesses.
- Ran two extra non-network adversarial checks in a temporary directory: (1) a malformed reset string containing a valid fragment parsed as a duration; (2) manual “confirmed used” reconciliation with zero rates changed spend from ₹0.02304 to ₹0.00.

## Critical issues

None found in the ordinary Gemini/Groq adapter dispatch path for the previously identified direct-constructor pricing bypass. See the remaining major findings below.

## Major issues

1. **Groq’s fallback daily window can reopen the local quota guard too soon after an explicit daily 429.** `part_b/providers/quota.py:146-164` sets `window_reset_at` to 24 hours after the provider entry’s first creation. A daily 429 without a valid request-reset duration sets `daily_exhausted=True`, but does not move `window_reset_at` (`part_b/providers/quota.py:1034-1060`). Once the original first-use window expires, `_should_reset_groq_window` resets the whole entry and clears `daily_exhausted`, regardless of how recently the daily 429 occurred. I reproduced this with a fake tracker: after a daily 429 at 23h59m into the window and no reset header, a new reservation was accepted two seconds later. This is not a conservative fallback after the provider explicitly said the daily quota is exhausted.

   Groq reset parsing also mixes semantically different headers. `_extract_groq_reset_seconds` takes the maximum of `x-ratelimit-reset-requests` and `x-ratelimit-reset-tokens` (`part_b/providers/groq.py:48-57`), but the latter is the token-per-minute reset, not the daily request reset. If the request-reset header is missing or invalid, a short token-reset value can be used to reset a daily-exhausted window. The current tests cover a valid request-reset header only (`tests/test_providers.py:437-490`). Further, `parse_reset_duration_seconds` uses `findall` without requiring the whole string to match (`part_b/providers/quota.py:51-70`); my adversarial input `garbage 1h tail` parsed as 3600 seconds rather than invalid. Groq documents relative reset headers and identifies request reset as RPD and token reset as TPM, but does not specify a midnight timezone. [Groq rate-limit headers](https://console.groq.com/docs/rate-limits).

   **Correction:** use only a valid `x-ratelimit-reset-requests` value to set the RPD window; strictly validate the complete duration string. If that header is absent/invalid after a daily 429, keep the daily block until a conservative full fallback interval measured from the 429 (or until verified server reset information), never until the remainder of an older window. Capture usable reset headers from successful responses as well: current adapter code processes Groq reset headers only in `_handle_rate_limit_error` (`part_b/providers/groq.py:255-277`), while Groq documentation says the non-`retry-after` limit headers are always included on responses.

2. **Manual “confirmed used” reconciliation can erase budget spend with zero pricing.** `QuotaTracker.resolve_reservation` requires confirmation and a reason, but when `outcome="confirmed_used"` includes token counts it only checks `pricing is not None` (`part_b/providers/quota.py:938-1006`); it does not call `validate_live_pricing_and_budget` or reject zero, negative, NaN, or infinite rates. I created a valid ₹0.02304 reservation, marked it ambiguous, then resolved it as **confirmed used** with `PricingRatesINR(0, 0)` and actual token counts. The resulting `total_spend_inr` became ₹0.00 and status became `manually_resolved`. The CLI currently does not expose pricing input, but the tracker method is callable by application code and the provided resolution API bypasses the validated pricing invariant.

   **Correction:** validate strictly positive finite rates before any `confirmed_used` re-pricing, and make the accounting transition reject any amount that would refund confirmed usage absent a separate `confirmed_no_usage` resolution. Add zero/negative/non-finite manual-resolution tests and verify ledger totals.

3. **The approved KB/evaluation files cannot be proven unchanged from this workspace’s Git snapshot.** `git status --short` shows `kb/knowledge_base.json` as modified and `eval/` as untracked; the prior Task 3.1 review already recorded these as existing phase artifacts, and the Task 3.2 log does not claim to edit them. There is no tracked Task 3.1 snapshot for a byte-for-byte comparison. I found no evidence in this review that Task 3.2 changed them, but cannot independently certify content identity across phases from the available Git baseline. Keep them treated as pre-existing changes; do not use the current status alone to claim a clean scope diff.

## Minor issues

1. **The happy-path zero-price bypass is closed on both request paths.** `GeminiProvider.generate()` and `GroqProvider.generate()` call `validate_live_pricing_and_budget()` before reservation/dispatch (`part_b/providers/gemini.py:78-102`; `part_b/providers/groq.py:87-110`); `QuotaTracker.check_and_reserve()` repeats validation and rejects a non-positive projection (`part_b/providers/quota.py:653-680`). The validator requires a `PricingRatesINR` instance, both finite rates strictly above zero, and a finite budget strictly above zero and below ₹200 (`part_b/providers/config.py:37-96`). Tests independently exercise missing, zero, negative, NaN, infinity, invalid type, and zero remaining budget for both fake SDK clients (`tests/test_providers.py:192-261`). The fake SDK call assertions verify no dispatch on those failures.

2. **Ambiguous API failures and interruptions now retain reservations correctly.** Provider calls persist the reservation before SDK dispatch. Gemini maps 5xx/unrecognized API errors and exceptions to `ambiguous`; Groq maps 5xx/status/network/unexpected exceptions to `ambiguous`; timeouts/connection errors do not release headroom (`part_b/providers/gemini.py:94-139, 198-239`; `part_b/providers/groq.py:113-215`). Uncaught process interruption leaves the already-persisted status `pending`; the CLI can inspect pending/ambiguous records. SDK automatic retries are disabled (`attempts=1`, `max_retries=0`), and the mocked tests cover timeout, 5xx, simulated pending recovery, and these retry settings (`tests/test_providers.py:493-646, 776-834`).

3. **Some definitely pre-dispatch local failures are conservatively left pending/ambiguous rather than released.** For example, an exception while constructing the Gemini request config occurs after reservation creation and falls through the generic exception handler, which marks it ambiguous (`part_b/providers/gemini.py:101-139`). This over-reserves rather than undercounts and is fail-safe for spend, but can require manual resolution for a request that never left the process. Consider isolating local request construction/validation before reservation or marking known local failures as `failed_before_dispatch`.

4. **README and `.env.example` accurately describe the local budget limitation.** `README.md:123-133, 137` and `.env.example:9-14` explicitly say the estimate cannot prove free-tier status or guarantee provider billing, and identify the character-based token estimator as heuristic. Therefore the documentation no longer presents the local estimate as a guaranteed billing ceiling. The strict `< ₹200` project decision remains an estimated preflight cap, not an externally enforceable spend ceiling.

## Reservation journal and state checks

- **Unique IDs / persistence before dispatch:** UUID IDs are generated while holding the file lock and the reservation plus aggregate usage are saved before returning it (`part_b/providers/quota.py:653-799`).
- **Reconciliation / duplicate protection:** completion and failure transitions look up the journal by ID and require `pending`; completed/failed/ambiguous records cannot be reconciled a second time as pending (`part_b/providers/quota.py:802-937`). State changes and totals are saved under thread + OS file locks. The concurrency test uses a frozen clock, distinct UUIDs, concurrent reservations and reconciliations, and asserts exact completed counts/tokens (`tests/test_providers.py:651-697`).
- **Restart / interruption:** pending and ambiguous records are persisted and remain listed after tracker recreation; rollover does not refund cumulative spend (`tests/test_providers.py:493-600`).
- **Manual resolution:** requires `confirm=True` and a non-empty reason, only accepts pending/ambiguous states, records the reason, and is atomic under the lock (`part_b/providers/quota.py:938-1032`). `confirmed_no_usage` is an explicit, intentional refund path; `confirmed_used` currently has the invalid-pricing defect above.
- **State integrity:** malformed/missing state and anchor path changes fail closed; ordinary restart persistence and explicit backup reset are tested (`tests/test_providers.py:291-404`). As documented in `PROJECT_STATUS.md:46`, deleting both local state and anchor together is still a deliberate local-history bypass; these files are not a tamper-proof provider quota control.

## Groq reset and Gemini Pacific checks

- The unsupported midnight UTC claim has been removed from implementation and project docs (`part_b/providers/quota.py:146-164`; `README.md:133`; `.env.example:42-47`).
- Gemini Pacific date bucketing remains in place and the tests exercise both PST and PDT boundaries (`part_b/providers/quota.py:134-144`; `tests/test_providers.py:406-434`). Google’s documented RPD reset is midnight Pacific time. [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).
- The Groq fallback is not yet safe enough to call conservative because of the daily-429 expiry issue above. Reset header parsing has valid-format assertions (`tests/test_providers.py:437-440`) but lacks missing/invalid request-header, token-header-only, malformed-with-valid-fragment, and late-in-window daily-429 tests.

## Scope and compatibility

- Provider selection remains restricted to `gemini` and `groq` (`part_b/providers/config.py:17-25`), and factory dispatch constructs only the selected provider (`part_b/providers/factory.py:17-61`). No automatic fallback was found; a mocked end-to-end no-fallback assertion is present in `tests/test_providers.py:776-834`.
- `part_b/baseline.py` still exposes `load_kb()`, `call_llm(system, user)`, and `answer(question)`; the test checks the three-value `call_llm` return and `answer` result fields (`part_b/baseline.py:12-48`; `tests/test_providers.py:861-877`).
- `part_b/retrieval.py` and `part_b/assistant.py` remain placeholder modules, and no `part_c` implementation files were listed. No retrieval/provider fallback or Part C feature was added in the inspected code.
- `.env.example` contains placeholders only. No credentials were inspected or exposed.

## Tests independently executed

| Check | Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest -q` | **40 passed, 0 failed, 0 skipped; 2.49s** |
| `.venv\Scripts\python.exe -m part_b.quota_cli --help` | Help printed; no visible RuntimeWarning |
| Fake-ledger manual-resolution adversarial check | **Finding reproduced:** confirmed-used resolution with zero rates lowered total spend from ₹0.02304 to ₹0.00 |
| Fake reset-parser / quota-window adversarial check | **Findings reproduced:** malformed partial-match duration parsed as 1 hour; quota re-opened after daily 429 with missing reset header once its original 24-hour window ended |

No test used a real API client or made a network request. The full suite’s CLI subprocess check also asserts clean stderr. Passing tests confirm only the assertions exercised; they do not establish provider billing behavior or an official Groq reset boundary.

## Remaining limitations and recommendation

- The existing tests independently verify the direct-constructor path for both providers. That specific Task 3.1 bypass is resolved.
- The local cost ceiling remains estimate-based, correctly disclosed in docs; it cannot guarantee zero billing or strict provider-side spend below ₹200.
- Fix Groq daily reset handling for missing/invalid request-reset metadata and for daily 429s late in the fallback interval. Validate complete reset-header strings and distinguish RPD from TPM headers.
- Validate pricing in `resolve_reservation` before confirmed-used reconciliation; add adversarial ledger assertions.
- **Keep live API testing blocked.** No live test should run until the two major findings are corrected and independently reviewed, and the account’s free-tier/billing state is verified outside this repository.
