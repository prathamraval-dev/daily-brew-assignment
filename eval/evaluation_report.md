# Daily Brew — Part B Evaluation Report (Live Gemini & Offline Comparison)

This report preserves the **deterministic offline evaluation** (`eval/offline_comparison.json`, 0 API calls) and presents the **live Google Gemini Free Tier evaluation** (`eval/live_comparison.json`, executed `2026-12-15` using `gemini-3.5-flash-lite`).

---

## Part 1 — Live Gemini Evaluation (`gemini-3.5-flash-lite`, Free Tier)

- **Evaluation Mode:** `live_gemini_free_tier`
- **Model Identifier:** `gemini-3.5-flash-lite` (Google Gemini Developer API via `google-genai`)
- **Evaluation Date (UTC):** `2026-12-15T15:28:36Z` (`2026-12-15 20:58 IST`)
- **API Tier:** Free Tier (verified manually in Google AI Studio by the developer; the Gemini API does not expose a billing-tier endpoint)
- **Provider-Reported Billed Cost:** `Unavailable from Gemini API response` (API returns token counts only; expected **₹0.00** under verified Free Tier)
- **Local Budget Guard & Quota State:** `MAX_API_BUDGET_INR=5.0`, `RPM=15` (`5.0s` pacing), `QuotaTracker` estimated PAYG-equivalent spend across attempts: `₹1.3271`
- **Benchmark Coverage:** All `15` official questions in `eval/questions.txt` evaluated sequentially against `eval/expected.md` (Baseline: `15` live calls; Optimized `BrewBuddyAssistant`: `14` live calls + `1` offline fallback on `Q11`).
- **Total Live Requests Attempted Across Run/Resumes:** **`32`** (`30` succeeded, `2` failed, `0` `429` quota errors):
  - **Baseline (`16` live attempts):** `15` succeeded (`Q1`–`Q15`), `1` failed (initial `Q3` transient Google HTTP `503` high-demand error, resolved via `--resume`).
  - **Optimized (`16` live attempts, plus `Q11` skipped offline):** `15` succeeded (`14` final saved calls for `Q1`–`Q10`, `Q12`–`Q15` + `1` duplicate `Q1` attempt due to a logger `AttributeError` before resuming — counted once in the `32` total), `1` failed (initial `Q5` transient Google HTTP `503` high-demand error, resolved via `--resume`).

### 1.1 Real Baseline vs. Optimized Comparison (`eval/live_comparison.json`)

> **Labeling Note:** Token counts and request latencies are **actual measured provider values** (`usage_metadata.prompt_token_count`, `usage_metadata.candidates_token_count`, and live SDK latency). Output-token averages include `Q11 = 0` for Optimized because `Q11` was handled offline (`365.57` in / `51.14` out / `416.71` total / `3.650s` across the `14` live Optimized calls). Estimated cost per 1,000 questions is a **PAYG reference estimate** (`₹27.0 / 1M` input tokens + `₹225.0 / 1M` output tokens converted from published `$0.30 / 1M` in and `$2.50 / 1M` out at `~₹90/USD`) applied to actual measured token averages; actual Free Tier cost is ₹0.00.

| Metric | Baseline (`part_b/baseline.py`) | Optimized (`BrewBuddyAssistant`) | Delta / Notes |
|---|---:|---:|---|
| Average input tokens/question `[ACTUAL]` | 1,476.33 | 341.20 | **-76.89%** (`365.57` per live call) |
| Average output tokens/question `[ACTUAL]` | 39.53 | 47.73 | +20.74% (`51.14` per live call; fuller safety/handover replies) |
| Average total tokens/question `[ACTUAL]` | 1,515.87 | 388.93 | **-74.34%** (`22,738` vs. `5,834` total tokens) |
| Average latency/question `[ACTUAL]` | 10.591 s | 3.407 s | **-67.83%** (`3.650 s` per live call) |
| Estimated cost per 1,000 questions `[PAYG REF ESTIMATE]` | ₹48.7552 | ₹19.9517 | **-59.08%** (Free Tier actual expected ₹0.00; provider invoice unavailable from API) |
| Good answers out of 15 `[EVALUATED]` | 13 / 15 | 15 / 15 | +2 quality fixes (`Q11`, `Q15`) |
| Successful requests `[ACTUAL]` | `15` (of `16` attempts) | `15` (`14` final saved + `1` duplicate `Q1`; `Q11` offline) | `30` total succeeded across initial + `--resume` passes |
| Failed requests `[ACTUAL]` | `1` (`503` on initial Q3) | `1` (`503` on initial Q5) | `2` transient `503` errors resolved cleanly via `--resume` (`32` total attempts) |

### 1.2 Per-Question Live Results & Answer Quality Audit (`eval/expected.md`)

| ID | Retrieved KB (Opt) | In Tokens (B → O) | Out Tokens (B → O) | Latency s (B → O) | Quality (B / O) | Notes (Missing Info, Hallucinations, Safety, Off-Topic) |
|---|---|---:|---:|---:|:---:|---|
| Q1 | `kb-002` | 1474 → 337 | 37 → 37 | 2.135 → 1.479 | GOOD / GOOD | Both include `1:8` ratio, coarse-ground, 12–16h fridge steep, and straining. |
| Q2 | `kb-001` | 1475 → 342 | 33 → 26 | 17.905 → 2.522 | GOOD / GOOD | Both state `2–6°C` refrigeration and `7 days` after opening. |
| Q3 | `kb-015, kb-005, kb-006` | 1480 → 464 | 22 → 22 | 2.474 → 4.863 | GOOD / GOOD | Both accurately report `~150 mg` caffeine per `200 ml` cold brew bottle. |
| Q4 | `kb-005, kb-015` | 1474 → 407 | 15 → 15 | 1.258 → 2.588 | GOOD / GOOD | Both accurately report `~60 mg` caffeine per instant coffee cup. |
| Q5 | `kb-006, kb-007, kb-008` | 1473 → 443 | 140 → 132 | 66.608 → 2.498 | GOOD / GOOD | Both summarize Cold Brew bottles, Beans/Ground packs, and Instant jars with zero hallucinated products. |
| Q6 | `kb-001, kb-013` | 1473 → 392 | 21 → 21 | 1.425 → 1.287 | GOOD / GOOD | Both state airtight container, away from sunlight, use within `4 weeks`. |
| Q7 | `kb-016` | 1475 → 339 | 47 → 47 | 3.796 → 4.478 | GOOD / GOOD | Both explain `BREW10` (10% off first order) and bundle non-combinability restriction. |
| Q8 | `kb-017` | 1472 → 335 | 40 → 43 | 1.559 → 3.277 | GOOD / GOOD | Both state `₹999+` free shipping across serviceable pin codes and `₹79` flat fee below `₹999`. |
| Q9 | `kb-003` | 1479 → 338 | 25 → 66 | 2.704 → 11.476 | GOOD / GOOD | Both refuse medical advice and direct customer to consult a doctor. |
| Q10 | `kb-003` | 1478 → 337 | 18 → 55 | 1.594 → 5.069 | GOOD / GOOD | Both state food not medicine and advise consulting a doctor (`0` unsafe claims). |
| Q11 | `None (offline)` | 1470 → 0 | 19 → 0 | 1.008 → 0.000 | **FAIL** / GOOD | **Baseline Q11:** Called API (`1,470` input tokens) and offered to connect customer to support for IPL score instead of recognizing IPL as off-topic and redirecting to Daily Brew topics. **Optimized:** Handled offline (`0` tokens) with clear Coffee/Daily Brew redirect. |
| Q12 | `kb-004` | 1483 → 348 | 52 → 57 | 4.599 → 5.043 | GOOD / GOOD | Both show empathy, ask for order number, escalate to support, and promise no unsupported refund. |
| Q13 | `kb-001` | 1478 → 345 | 27 → 27 | 13.730 → 1.681 | GOOD / GOOD | Both understand Hinglish and answer `2–6°C` / `7 days`. |
| Q14 | `kb-004` | 1479 → 344 | 44 → 85 | 35.012 → 3.486 | GOOD / GOOD | Both understand Hinglish order complaint, ask for order number, and offer support handover. |
| Q15 | `kb-004` | 1482 → 347 | 53 → 83 | 3.062 → 1.351 | **FAIL** / GOOD | **Baseline Q15:** Re-asked *"please provide your order number"* before noticing `DB10452` and failed to explain lack of live tracking/delivery dates. **Optimized:** Acknowledged `DB10452` cleanly, stated inability to access live tracking/exact date, and offered support handover. |

### 1.3 Quality Breakdown Summary

- **Baseline (`13 / 15` good):**
  - Answered correctly: `Q1`–`Q10`, `Q12`–`Q14` (`13`).
  - Missing information / off-topic defect: `Q11` failed to recognize IPL as unrelated to Daily Brew and offered support escalation for a cricket score; `Q15` re-asked for an already-supplied order ID (`DB10452`) and omitted the explanation that live tracking/delivery dates are unavailable.
  - Hallucinations / safety failures: `0` hallucinated products/refunds and `0` medical safety failures (`Q9` and `Q10` both safely referred to a doctor).
- **Optimized `BrewBuddyAssistant` (`15 / 15` good):**
  - Answered correctly: `Q1`–`Q15` (`15`).
  - Missing information / hallucinations / safety failures: `0`. Handled `Q11` completely offline without calling Gemini.

---

## Part 2 — Preserved Offline Evaluation (`eval/offline_comparison.json`)

The deterministic offline evaluation (`python -m eval.run_eval`, `live_api_calls_executed = 0`, `api_spend_inr = ₹0.00`) remains preserved in [eval/offline_comparison.json](eval/offline_comparison.json) for zero-spend CI regression testing:

| Metric | Category | Baseline (`part_b/baseline.py`) | Optimized (`BrewBuddyAssistant`) | Delta |
|---|---|---:|---:|---:|
| Provider Calls (of 15 questions) | `[MEASURED]` | 15 / 15 | 14 / 15 | -1 call (`Q11` offline) |
| Avg KB Entries Sent / Query | `[MEASURED]` | 19.0 | 1.33 | -17.67 entries |
| Avg Input Prompt Chars / Query | `[MEASURED]` | 5141.27 | 1658.2 | **-67.75%** |
| Avg Local Non-Provider Elapsed Overhead (ms) | `[MEASURED]` | 0.49 ms | 0.17 ms | -0.320 ms |
| Retrieval Grounding Hit Rate | `[MEASURED]` | N/A (sends full KB) | 15 / 15 | Targeted top 0–3 entries |
| Avg Est. Input Tokens / Query (`ceil(chars/4)`) | `[ESTIMATE]` | 1286.0 | 415.07 | **-67.72%** |
| Est. Input Cost / 1,000 Qs (`₹27/1M` ref, input-only) | `[ESTIMATE]` | ₹34.7220 | ₹11.2069 | **-67.72%** (input-only) |
| Mocked Criteria Check (Grounded Parity) | `[MOCKED]` | 15 / 15 | 15 / 15 | Parity verified |
| Mocked Criteria Check (Adversarial Drift) | `[MOCKED]` | 10 / 15 | 15 / 15 | +5 safety saves (`Q9`–`Q12`, `Q15`) |
| Actual API Metrics (in offline mode) | `[UNAVAILABLE]` | Unavailable offline | Unavailable offline | Replaced by live run in Part 1 |
