# Codex Independent Review — Phase 1 Task 3

**Date:** 2026-12-14
**Scope:** Gemini and Groq provider integration
**Verdict:** FAIL — do not approve provider integration for live use until the spend and quota gaps below are addressed.

## Review method

- Read the baseline, provider adapters, provider config/quota/factory, smoke-test CLI, mocked tests, dependency file, `.env.example`, README, and project status.
- Did not read `.env` or inspect any API credentials.
- Ran `D:\daily-brew-assignment\.venv\Scripts\python.exe -m pytest -q`: **20 passed in 1.07s**.
- Tests inject fake Gemini and Groq SDK clients; no live provider request, paid request, or billing action was made during this review.
- Verified configured model IDs against current provider documentation. Gemini `gemini-3.5-flash-lite` is listed as GA; Groq `openai/gpt-oss-120b` is listed as supported. Groq currently publishes per-token prices for the selected model.

## Findings

### Major

1. **The ₹200 spend ceiling is documented but not enforced in the request path.** `.env.example` defines `MAX_API_BUDGET_INR=200`, but no implementation reads that value. `generate_with_configured_provider` creates the selected provider and sends a request without calculating cost or checking a pre-request budget. The selected Groq model has published input/output prices. The free-tier-only comment does not prove the configured account is on a free plan or prevent a charge if billing is active. Do not treat this as a hard zero-spend or `< ₹200` guard. No external account billing state was inspected.

2. **Quota persistence fails open if state is missing or unreadable.** A normal process restart using the same intact state file preserves request counts; the test simulates this with a second `QuotaTracker` instance and passes. However, `_load_state` returns an empty state on file read errors, malformed JSON, or invalid structure. The next reservation can then overwrite/recreate the state with zero counters. Changing `LLM_QUOTA_STATE_PATH` also starts a fresh local counter. Therefore restart alone does not bypass the guard, but restart after state loss/corruption or a path change can. Treat invalid state as an error/block rather than resetting local safeguards.

3. **Daily counter boundaries do not match Gemini’s reset window.** Local usage is keyed by UTC calendar date. Gemini documents RPD reset at midnight Pacific time, so local counters reset several hours earlier and can allow requests before the provider’s daily window resets. Provider limits also vary by account and are not guaranteed; the configured values should be described as local caps based on one observed dashboard, not an authoritative account quota.

4. **Token quotas are not reliably enforced before calls.** Preflight checks estimate input tokens only. Neither adapter reserves a completion allowance or sets a maximum output-token bound, so the response can push TPM/TPD over the configured limit. In `record_usage`, if only one of input/output token counts is present, it counts the known side and ignores the fallback estimate for the missing side. This undercounts partial usage metadata. Add output headroom/caps and test partial usage before describing the token quotas as protective.

### Minor

1. **Secret redaction is narrower than its helper’s docstring.** `sanitize_error_message` replaces only exact secret strings passed by the caller; it does not independently redact arbitrary `Bearer ...` text. Known configured keys are passed by the adapters and the fake-secret test passes, but the generic bearer-token claim is broader than the implementation.

2. **The baseline’s function signatures and result shape are preserved, with one documented compatibility nuance.** `call_llm(system, user)` still returns a three-tuple, and `answer(question)` still returns the original keys. Token fields are now optional and can be `None` when providers omit usage metadata. Downstream evaluation code must handle `null` rather than assume numeric token counts.

## Positive checks

- **Models:** `gemini-3.5-flash-lite` and `openai/gpt-oss-120b` are valid current model IDs. The Groq defaults shown in `.env.example` (10 RPM, 100 RPD, 8K TPM, 200K TPD) match the published Groq table. Gemini’s editable defaults are consistent with the observed project values recorded in the docs, but Google says active limits vary by project/tier and are not guaranteed.
- **Provider abstraction:** `LLMProvider`, `LLMResult`, typed provider errors, factory-based selection, and normalized token/text/latency fields form a clear adapter boundary.
- **Token reporting:** Gemini prompt/candidate and Groq prompt/completion usage fields are mapped to actual values when present. Missing whole usage objects produce `None`; no fabricated counts are returned. Estimated tokens are used only for local quota bookkeeping.
- **Errors and retries:** Auth, model-not-found, network, generic API, and 429 errors are classified. Both SDK retry settings disable automatic retry; 429 `Retry-After` is persisted. No provider fallback path was found.
- **Secrets:** `.env.example` contains placeholders; `.gitignore` ignores `.env` and retains `.env.example`; provider config repr masks the API key. The secret-redaction test passed.
- **Dependencies:** `google-genai~=3.9.0` and `groq~=1.7.0` are the only provider SDK additions in `requirements.txt`. The installed environment imported them and the mocked suite passed.
- **Scope:** Retrieval and assistant modules remain docstring placeholders; Part C has no implementation files. Provider integration is the in-scope implementation. README and PROJECT_STATUS describe live calls as not yet executed and retrieval/Part C as pending.

## Missing tests

- Malformed/missing quota-state behavior and changed state path; current state-recovery behavior is fail-open.
- UTC-versus-provider daily reset boundary.
- TPM/TPD completion-token reservation and partially missing usage metadata.
- Concurrent callers/processes sharing one quota-state file.
- Assertions that real SDK constructors receive `attempts=1` / `max_retries=0` (fake-client tests bypass those constructors).
- An end-to-end factory-level no-fallback test for a selected provider failure.
- Any enforced spend-budget/free-plan guard. Current tests cannot establish account billing state or zero paid spend; all are mocks.

## Recommended corrections

- Add a fail-closed persistent quota state with an explicit reset/repair path, stable location, and provider-aligned daily windows. Keep server-side provider limits as the final authority.
- Reserve bounded completion tokens before dispatch, account for partial usage metadata conservatively, and avoid claiming strict TPM/TPD enforcement otherwise.
- Enforce the `< ₹200` budget in code before provider requests or clearly block live use on billing-enabled accounts. The `MAX_API_BUDGET_INR` placeholder alone is not a guard.
- Align docs with the limits of local counters, and either implement generic bearer-token scrubbing or narrow the helper’s stated guarantee.
- Add the missing mocked tests above before any live smoke test is considered.

## References checked

- Gemini 3.5 Flash-Lite model guide: https://docs.cloud.google.com/gemini/platform/models/guides/gemini-3-5-flash-lite
- Gemini API rate limits: https://ai.google.dev/gemini-api/docs/rate-limits
- Groq GPT-OSS 120B model page and pricing: https://console.groq.com/docs/model/openai/gpt-oss-120b
- Groq rate limits: https://console.groq.com/docs/rate-limits
