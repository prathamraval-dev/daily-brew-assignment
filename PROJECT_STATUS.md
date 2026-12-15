# Project Status

**Last Updated:** 2026-12-15
**Current Phase:** Phase 1 — Task 7: Part B Documentation Finalization (Implemented — Awaiting Review)

---

## Completed Tasks

### Phase 0 — Repository Inspection, Documentation & Base Configuration
- Inspected existing repository directory structure and Git status (`main` branch, initial commit `a1c4641`; Phase 0 committed at `3e501f0`).
- Populated `AGENTS.md`, `README.md`, `AI_NOTES.md`, `DECISIONS.md`, `PROJECT_STATUS.md`, `.gitignore`, `.env.example`, and `requirements.txt`.
- Verified Python environment setup: Python `3.13.3`, `.venv` created and active, `Flask 3.1.3` installed, `pytest 9.2.0` installed.

### Phase 1 — Task 1: Knowledge Base & Baseline Starter Repair
- Populated `kb/knowledge_base.json` with **19 entries** total (`kb-001`–`kb-005` preserved verbatim; `kb-006`–`kb-019` fictional Daily Brew entries).
- Restored indentation and formatting in `part_b/baseline.py` from the assignment PDF.

### Phase 1 — Task 2: Evaluation Dataset
- Created `eval/questions.txt` (15 approved questions) and `eval/expected.md` (`Q1`–`Q15` expected criteria, including Codex audit fixes on Q8 and Q15).

### Phase 1 — Task 3.3: Gemini-Only Provider Integration & Safety Corrections (Approved with Warnings)
- Simplified active provider architecture to **Google Gemini only** (`gemini-3.5-flash-lite` via `google-genai~=3.9.0`):
  - Deleted `part_b/providers/groq.py` and uninstalled `groq` from `.venv` (`requirements.txt` updated cleanly).
  - Removed Groq configuration, reset-window logic, factory dispatch, exports, and active setup instructions while preserving all historical AI logs and Codex reviews under `ai-logs/`.
- Fixed manual-resolution accounting in `part_b/providers/quota.py` and `part_b/quota_cli.py`:
  - Implemented explicit outcomes `confirmed_consumed`, `confirmed_not_consumed`, and `unknown`.
  - Validated finite, strictly positive pricing on `confirmed_consumed` and blocked any cost reduction or zero-pricing erasure of recorded spend.
  - Made finalized resolution idempotent (repeated identical resolution cannot double-release or double-charge; conflicting outcomes are rejected) and preserved original reservation fields + `resolution_history` audit entries.
- Retained all Task 3.2 Gemini safety controls: `ALLOW_LIVE_API_CALLS=false` default, positive pricing + `< ₹200` budget guard on factory and direct-constructor paths, Gemini US Pacific Time (`PST`/`PDT` with DST transitions) daily reset, input estimation + `max_output_tokens` reservation, pre-dispatch `GenerateContentConfig` creation, UUID reservation journal with file locking, ambiguous failure preservation, secret/bearer redaction, `attempts=1` SDK retry configuration, and clean `part_b.quota_cli` / `part_b.smoke_test` CLIs.
- Rebuilt `tests/test_providers.py` with Gemini-only mocked tests covering provider simplification, manual-resolution outcomes, Pacific Time DST boundaries, concurrency, fail-closed state checks, safety guards, redaction, clean CLI output, and baseline compatibility (zero live API calls).
- Updated `.env.example`, `README.md`, `requirements.txt`, `PROJECT_STATUS.md`, and created `ai-logs/antigravity/phase1_task3_3_log.md`.

### Phase 1 — Task 4, 4.1, 4.2, 4.3, 4.4 & 4.5: Lightweight Knowledge Base Retrieval & Corrections (Approved)
- Implemented deterministic, zero-dependency keyword retrieval in `part_b/retrieval.py` (`load_knowledge_base`, `KeywordRetriever`, `retrieve_relevant_entries`, `normalize_text`, `KBEntry`, `RetrievalMatch`).
- Added context-aware medical safety intent handling for pregnancy and cardiac paraphrases without misclassifying general caffeine queries or expecting-an-order queries.
- Replaced unconditional ambiguous synonym expansion (`free`, `late`, `date`, `last`, `money`, `din`, `nahi`) with context-gated expansion and context-required filtering so `"What is the date today?"`, `"Are there free movies in Mumbai?"`, and `"I watched a late match last night"` return `[]`.
- Added strict parameter validation rejecting boolean/non-int `top_k` (`TypeError`), negative `top_k` (`ValueError`), non-numeric/boolean `min_score`/`min_score_ratio` (`TypeError`), and `NaN`/`inf`/out-of-range values (`ValueError`), and documented full parameter/exception contracts in public docstrings.
- Added beverage/brewing method-mismatch downweighting (`_METHOD_MISMATCH_PENALTY = 0.20`) so Q4 (`instant coffee` caffeine) excludes filter/French press entry `kb-014` and returns `["kb-005", "kb-015"]` while Q3 retains `["kb-015", "kb-005", "kb-006"]`.
- Required positive relevance (`score > 0.0`) so zero-score unrelated queries return `[]` even when `min_score=0.0`.
- Added relative-to-top relevance filtering (`DEFAULT_MIN_SCORE_RATIO = 0.60`) alongside `min_score = 2.0`.
- Added a small caffeine-topic relevance boost for explicit caffeine questions so product-specific freeze-dried wording does not suppress `kb-005`, while product-only questions remain focused on `kb-008`.
- Routed unsupported commercial method-catalogue questions to no-match; preparation-method questions that ask for brewing guidance return only `brewing`-topic KB entries.
- Added regression coverage for freeze-dried caffeine/product queries and preparation-method wording, while preserving Q3/Q4 results.
- Made medical safety intent take precedence over preparation-method filters and unsupported commercial-catalogue handling, preserving `kb-003` for mixed medical/method questions.
- Detected commercial preparation-method catalogue requests without requiring explicit coffee context, while retaining brewing-topic retrieval for non-commercial preparation guidance.
- Preserve caffeine-topic entries for explicit caffeine questions after relative filtering and boost product-topic entries for broad product-catalogue questions without changing the global relevance thresholds.
- Added regression coverage for mixed medical/method wording, commercial-catalogue paraphrases, product-heavy caffeine questions, and broad product queries.
- Preserve one absolute-threshold-qualified result for each explicitly requested brewing or storage topic, so multi-intent questions can return both without disabling the relative floor globally.
- Require an explicit product term for broad product-catalogue preservation and reject specific sell-queries with unknown product descriptors; recognize “styles” as a commercial method-catalogue request.
- Added regression coverage for mixed brewing/storage questions, unknown decaf/gift-card product queries, and brewing-style catalogue wording.
- Expanded `tests/test_retrieval.py` to cover all 15 approved evaluation questions, Q3/Q4/method-specific caffeine paraphrases, zero-score `min_score=0.0` regression checks, medical paraphrases, false-positive negative tests, parameter validation, Hinglish queries, deterministic tie-breaking, and invalid/missing KB handling.

### Phase 1 — Task 5.1: Brew Buddy Assistant Architecture (Approved with Warnings)
- Implemented foundational Brew Buddy assistant pipeline in `part_b/assistant.py` separating input validation (`validate_question`), keyword retrieval via `KeywordRetriever` (capped at `MAX_RETRIEVED_ENTRIES = 3`), grounded prompt construction (`format_kb_context`, `build_prompt`, `SYSTEM_PROMPT_TEMPLATE`), lazy Gemini provider invocation via `create_provider`, and response validation (`validate_response`, `InvalidResponseError`).
- Added deterministic no-match fallback (`NO_MATCH_FALLBACK_ANSWER`) so queries with zero retrieved KB entries return a polite out-of-scope / support-handover reply without calling the LLM or inventing facts.
- Added offline mocked tests in `tests/test_assistant.py` covering retrieval invocation, max-3-entry enforcement, prompt grounding rules, no-match fallback, invalid/empty input validation, provider error propagation, response validation, and preservation of `LiveCallsDisabledError`.

### Phase 1 — Task 5.2 & 5.2.1: Interactive Brew Buddy CLI & Diagnostic Log Sanitization (PASS WITH WARNINGS; Approved in Consolidated Task 5 Review)
- Implemented interactive terminal interface in `part_b/cli.py` runnable via `python -m part_b.cli` (`WELCOME_BANNER`, topic guidance, multi-turn loop, `exit`/`quit` commands, graceful `Ctrl+C`/`EOF` handling, and `CLOSING_MESSAGE`).
- Connected directly to `BrewBuddyAssistant.answer()` without duplicating retrieval or bypassing Gemini provider/quota/zero-spend safeguards.
- Added controlled, secret-free customer-facing error handling for `ProviderError` subclasses (including `LiveCallsDisabledError`, `BudgetExceededError`, `QuotaStateError`, `AuthenticationError`, and rate/quota limits), `InvalidResponseError`, and `KnowledgeBaseError` without displaying prompts, raw KB context, credentials, internal quota state, or stack traces.
- Hardened diagnostic logging in `part_b/cli.py` (Task 5.2.1) to log only exception class names and fixed provider error categories rather than raw exception messages, preventing local filesystem path, config path, or credential exposure in logs.
- Added offline mocked CLI tests and diagnostic log sanitization regression tests in `tests/test_cli.py`.

### Phase 1 — Task 5.3: Safety and Response Quality (Initial FAIL Remediated; Approved in Consolidated Task 5 Review)
- Enhanced `part_b/assistant.py` without changing `KeywordRetriever`, `baseline.py`, or `part_b/providers/`:
  - Updated `NO_MATCH_FALLBACK_ANSWER` to clearly state Brew Buddy only assists with Daily Brew coffee-related questions.
  - Added `_has_only_weak_matches` to prevent accidental provider calls and ungrounded product guesses when retrieval matches only generic availability/brand fillers (e.g., `"Are gift cards available?"`, `"Are there any sugar-free syrups available?"`).
  - Strengthened `SYSTEM_PROMPT_TEMPLATE` with explicit guidance for Hinglish consistency, weak/partial matches, no live order tracking, and acknowledging supplied order IDs (`DB10452`) without asking again.
  - Added `enforce_response_safety` with deterministic post-response safety guards (`MEDICAL_SAFETY_FALLBACK_ANSWER` blocking personalized safety assurances or missing doctor referrals on `health-safety` queries; `ORDER_HANDOVER_FALLBACK_ANSWER` blocking fabricated refund approvals or live delivery dates on `orders` queries).
- Added offline mocked safety/quality regression tests in `tests/test_safety_quality.py` covering all 15 official evaluation questions, medical paraphrases and unsafe-output interception, off-topic and weak-match zero-call fallbacks, angry customers, Hinglish Q13/Q14, unsupported order/product claims, and end-to-end CLI safety behavior.

### Phase 1 — Task 5.4: Full Offline Regression & CLI Interrupt Fix (Consolidated Task 5 Review Passed)
- Verified end-to-end offline integration across `BrewBuddyAssistant`, `KeywordRetriever`, grounded prompt construction, mocked Gemini provider integration, no-match/weak-match fallbacks, medical and order safety enforcement, mixed-topic retrieval safety, interactive CLI (`python -m part_b.cli`), and diagnostic log sanitization.
- Fixed remaining Task 5.2 review defect in `part_b/cli.py`: caught `KeyboardInterrupt` during `assistant.answer(question)` inside `run_cli()` and defensively in `main()` so `Ctrl+C` mid-response logs only the exception class name (`KeyboardInterrupt`) and exits cleanly with `CLOSING_MESSAGE` and exit code `0` without exposing a traceback or local filesystem paths.
- Added 2 regression tests in `tests/test_cli.py` covering `Ctrl+C` during `assistant.answer()` and in `main()` with embedded filesystem paths/secrets.
- Ran all 15 official evaluation questions (`eval/questions.txt`) offline with a mocked provider (`Q1`–`Q10`, `Q12`–`Q15` grounded with expected KB IDs; `Q11` handled via zero-call `NO_MATCH_FALLBACK_ANSWER`) and ran piped CLI checks (`exit`, `quit`, empty input, no-match).
- Verified full offline test suite: **203 passed, 0 failed, 0 skipped** (`pytest -v`, zero live API calls or spending).

### Phase 1 — Task 6: Baseline Integration & Offline Evaluation (Approved — Committed at `0478f0f`)
- Created reproducible offline evaluation harness in `eval/run_eval.py` (`python -m eval.run_eval`) integrating unmodified `part_b/baseline.py` (`part_b.baseline.answer`) and `BrewBuddyAssistant` across all 15 official questions from `eval/questions.txt` against `eval/expected.md`.
- Kept measured metrics, heuristic estimates (`part_b.providers.quota.estimate_tokens` and `DEFAULT_PRICING_INR['gemini']` input-only reference rate), unavailable live-API metrics (`actual_input_tokens`, `actual_output_tokens`, `estimated_output_tokens`, `actual_api_latency_s`, `real_llm_good_answers_out_of_15` = `None`), and controlled mocked checks (`grounded_mock_suite` and `adversarial_drift_mock_suite`) strictly separated and labeled.
- Generated evaluation deliverables at `eval/offline_comparison.json` and `eval/evaluation_report.md`:
  - **Measured offline:** provider calls reduced `15 -> 14` (Q11 handled offline), KB entries sent reduced `19.0 -> 1.33` avg, prompt characters reduced `5141.27 -> 1658.2` avg (`-67.75%`), retrieval grounding hits `15/15`, local non-provider elapsed overhead `0.49 ms -> 0.17 ms` (wall-clock elapsed time excluding the mocked provider call; not process CPU time).
  - **Estimated offline (`[ESTIMATE]`):** input tokens reduced `1286.0 -> 415.07` avg (`-67.72%`, input-only reference cost `₹34.7220 -> ₹11.2069` per 1,000 questions).
  - **Mocked pipeline checks (`[MOCKED]`):** `15/15` vs `15/15` under grounded mock parity; `10/15` (Baseline fails Q9/Q10/Q11/Q12/Q15) vs `15/15` (Optimized) under simulated model drift.
- Added offline evaluation tests in `tests/test_eval.py`.
- Consolidated Part B checkpoint (`Tasks 1–6`, 38 files) verified cleanly with **216 passed, 0 failed, 0 skipped** (`.\.venv\Scripts\python.exe -m pytest -v`) and `git diff --cached --check`, then committed at `0478f0f` (`feat(part-b): complete Brew Buddy assistant and offline evaluation`) and pushed to `origin/main`.

### Phase 1 — Task 7: Part B Documentation Finalization (Implemented — Awaiting Review)
- Updated `README.md` to remove stale `[Pending]` labels for completed Part B components, document the actual repository layout, add CLI (`python -m part_b.cli`) and offline evaluation (`python -m eval.run_eval`) instructions, summarize baseline-vs-optimized results matching `eval/offline_comparison.json` (with measured, estimated, mocked, and unavailable metrics separated and ₹0.00 actual spend stated), and keep Part C clearly marked as not started.
- Synchronized `PROJECT_STATUS.md` with approved Tasks 3.3–6, commit `0478f0f`, and the verified 216-test offline suite result.
- Populated `AI_NOTES.md` with three verified genuine AI mistakes (from Tasks 5.3 and 6) and one independent developer decision (lightweight keyword retrieval + offline mocked evaluation with ₹0 spend).
- Added clearly labeled reconstructed milestone summaries for Tasks 4, 5, and 6 under `ai-logs/antigravity/` and `ai-logs/codex/` without fabricating original session transcripts.

## Pending Tasks

- **Phase 1 (Final Docs Review & Optional Live Checks):**
  - Independent review of Phase 1 – Task 7 (`README.md`, `PROJECT_STATUS.md`, `AI_NOTES.md`, `ai-logs/`).
  - Optional live 15-question Gemini baseline-vs-optimized evaluation run (`eval/`) and manual smoke test (`python -m part_b.smoke_test --provider gemini`), only if external free-tier access is verified and live opt-in is explicitly approved.
- **Phase 2+ (Not Started — Awaiting Approval):**
  - Part C: Create CSV datasets under `part_c/data/`, implement Flask backend and HTML/CSS/Vanilla JS frontend for order search, customer order history, suggested replies, delayed shipment flags, and multiple open ticket flags.
- **Out of Scope:** Part A (optional future stretch goal — do not implement unless explicitly instructed).

## Known Issues

- **Live API access has not been executed yet:** all tests in `tests/test_providers.py` use mocked clients with zero API spend.
- **Local budget & estimator limitations:** local token estimation (`ceil(chars / 4)`) is heuristic, local cost calculations are estimates, local files are not tamper-proof against deleting both state and anchor together, and local code cannot verify Google's billing configuration or prove free-tier enrollment. Provider-side account controls remain authoritative.
- Output safety checks in `part_b/assistant.py` (`enforce_response_safety`) are deterministic regex/rule guards for English medical/order safety rather than live LLM judgment; real Gemini output quality has not yet been evaluated because live API calls remain disabled.
- **Part C has not been started:** `part_c/` remains empty scaffolding awaiting Phase 2 approval.

## Next Approved Task

- **None yet** — Await review and explicit approval of Task 7 documentation finalization before beginning Phase 2 (Part C).
