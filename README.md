# Daily Brew Assignment

Tech Intern Take-home Assignment for **Daily Brew**, a fictional Direct-to-Consumer (D2C) coffee company.

## Project Overview

This repository houses the completed **Part B (Brew Buddy AI Customer Assistant)** implementation and offline evaluation, alongside planning scaffolding for **Part C (Order Tracking Support Tool)**:

1. **Part B (Mandatory — Complete Offline Checkpoint `0478f0f`):** A knowledge-base-backed customer assistant (`part_b/`) preserving the original full-KB baseline (`part_b/baseline.py`), lightweight deterministic keyword retrieval (`part_b/retrieval.py`), grounded prompt & safety enforcement (`part_b/assistant.py`), an interactive terminal CLI (`part_b/cli.py`), a modular Google Gemini adapter with strict zero-spend safeguards (`part_b/providers/`), and a reproducible offline baseline-vs-optimized evaluation (`eval/`).
2. **Part C (Selected Track — Not Started):** Order Tracking Support Tool (Flask backend + HTML/CSS/Vanilla JS frontend + CSV order/ticket datasets under `part_c/`).

> **Note:** Part A is an optional future stretch goal and is out of scope unless explicitly requested.

## Assignment Objectives

- Build a maintainable, low-cost, modular customer support assistant (**Part B**) using a single JSON knowledge base (`kb/knowledge_base.json`) and lightweight deterministic keyword retrieval (`part_b/retrieval.py`).
- Preserve the original baseline implementation's interface and purpose (`part_b/baseline.py`) and compare baseline vs. optimized retrieval across the 15-question benchmark (`eval/questions.txt`, `eval/expected.md`) while keeping actual API expenditure at **₹0.00** (strictly below the ₹200 assignment ceiling).
- Deliver a clean Flask + HTML/CSS/Vanilla JS Order Tracking Support Tool (**Part C**) backed by CSV order data *(not yet started)*.
- Maintain transparent engineering documentation ([DECISIONS.md](DECISIONS.md), [AI_NOTES.md](AI_NOTES.md), [PROJECT_STATUS.md](PROJECT_STATUS.md), [AGENTS.md](AGENTS.md), and [ai-logs/](ai-logs/)).

## Implemented & Planned Features

### Part B — Brew Buddy AI Customer Assistant (Complete — Offline Verified)
- Single-file knowledge base (`kb/knowledge_base.json`, 19 entries: 5 supplied facts + 14 fictional Daily Brew entries)
- Preserved baseline assistant implementation (`part_b/baseline.py`)
- Modular Google Gemini provider adapter with quota, reservation journal, and zero-spend guards (`part_b/providers/`)
- Single-provider smoke test CLI (`part_b/smoke_test.py`) and quota journal recovery CLI (`part_b/quota_cli.py`)
- Lightweight deterministic keyword-based retrieval optimization (`part_b/retrieval.py`, max 3 entries, Hinglish & medical-intent aware, unsupported commercial-catalog & weak-match guards)
- Optimized assistant (`part_b/assistant.py`) with grounded prompting, no-match/weak-match short-circuits, and deterministic medical/order post-response safety guards
- Interactive terminal chat CLI (`part_b/cli.py` via `python -m part_b.cli`) with secret-free error handling and sanitized diagnostic logs
- 15-question benchmark dataset (`eval/questions.txt`, `eval/expected.md`) and reproducible offline evaluation harness (`eval/run_eval.py`, `eval/offline_comparison.json`, `eval/evaluation_report.md`)
- `[Pending — Optional]` Live Gemini 15-question run (only if explicit local opt-in and free-tier verification are enabled; actual API spend remains **₹0.00**)

### Part C — Order Tracking Support Tool `[Not Started]`
- `[Pending]` CSV order and support dataset (`part_c/data/`)
- `[Pending]` Search orders by order ID, customer phone, or AWB
- `[Pending]` Customer order history view
- `[Pending]` Delayed shipment detection flags
- `[Pending]` Multiple open ticket detection flags
- `[Pending]` Editable suggested reply templates for support agents
- `[Pending]` Flask backend and HTML/CSS/Vanilla JS frontend (`part_c/templates/`, `part_c/static/`)

### Testing & Evaluation
- **Automated offline suite (`pytest -v`):** **216 passed, 0 failed, 0 skipped** across `tests/test_assistant.py`, `tests/test_cli.py`, `tests/test_eval.py`, `tests/test_providers.py`, `tests/test_retrieval.py`, and `tests/test_safety_quality.py` (mocked clients, zero live API calls, ₹0.00 spend).
- `[Pending]` Part C unit/route tests once Part C is approved and implemented.

## Repository Structure

```text
daily-brew-assignment/
├── .env.example                    # Non-secret environment variable placeholders
├── .gitignore                      # Git ignore rules (.env, .venv, caches, runtime state)
├── AGENTS.md                       # AI coding agent instructions and standards
├── AI_NOTES.md                     # Genuine AI mistakes and independent decision log
├── DECISIONS.md                    # Architectural decisions and rationale
├── PROJECT_STATUS.md               # Phase-by-phase progress tracker
├── README.md                       # Project overview, usage, and evaluation summary
├── requirements.txt                # Minimal Python dependencies (Flask, pytest, google-genai)
├── ai-logs/                        # Antigravity & Codex collaboration logs / summaries
│   ├── antigravity/                # Implementation logs & reconstructed milestone summaries
│   └── codex/                      # Independent review logs & reconstructed review summary
├── eval/                           # 15-question benchmark, offline harness & reports
│   ├── __init__.py                 # Evaluation package marker
│   ├── questions.txt               # 15 official evaluation questions (Q1–Q15)
│   ├── expected.md                 # Expected-answer criteria for Q1–Q15
│   ├── run_eval.py                 # Reproducible offline Baseline vs. Optimized harness
│   ├── offline_comparison.json     # Structured per-question & aggregate comparison output
│   └── evaluation_report.md        # Human-readable offline evaluation report
├── kb/
│   └── knowledge_base.json         # Single JSON knowledge base (19 entries)
├── part_b/                         # Brew Buddy AI assistant & providers
│   ├── __init__.py                 # Package marker
│   ├── assistant.py                # Grounded assistant, prompt builder & safety guards
│   ├── baseline.py                 # Preserved baseline script wired to configured provider
│   ├── cli.py                      # Interactive terminal CLI (python -m part_b.cli)
│   ├── quota_cli.py                # Operator CLI for quota journal inspection/reset/resolution
│   ├── retrieval.py                # Lightweight deterministic keyword retriever
│   ├── smoke_test.py               # Single-prompt provider verification CLI
│   └── providers/                  # Modular Gemini adapter, factory, config, quota journal
│       ├── __init__.py
│       ├── base.py
│       ├── config.py
│       ├── factory.py
│       ├── gemini.py
│       └── quota.py
├── part_c/                         # [Not Started] Order Tracking Support Tool (empty scaffolding)
│   ├── data/
│   ├── static/
│   │   ├── css/
│   │   └── js/
│   └── templates/
└── tests/                          # Offline pytest suite (216 tests)
    ├── test_assistant.py
    ├── test_cli.py
    ├── test_eval.py
    ├── test_providers.py
    ├── test_retrieval.py
    └── test_safety_quality.py
```

See [DECISIONS.md](DECISIONS.md) for the rationale behind key architectural choices.

## Setup & Usage Instructions

### Prerequisites

- Python 3.10+ (verified environment: Python `3.13.3`)
- Git

### 1. Create and Activate a Virtual Environment

On Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Environment Variables & Explicit Live Opt-In

Copy `.env.example` to `.env` if preparing for an optional manual live run (never commit `.env` or share secrets):

```powershell
Copy-Item .env.example .env
```

Active provider configuration in `.env` (only Google Gemini is permitted):
- **Provider:** `LLM_PROVIDER=gemini`
- **Model ID:** `GEMINI_MODEL=gemini-3.5-flash-lite`
- **API Key:** `GEMINI_API_KEY=<your-local-key>`

**Explicit Live-Request Opt-In:**
- Live API requests are **disabled by default** (`ALLOW_LIVE_API_CALLS=false` and `MAX_API_BUDGET_INR=0`).
- Offline tests, the offline evaluation harness (`python -m eval.run_eval`), and no-match CLI queries run with **zero live API calls** and **₹0.00 spend**.
- Before running any live call, independently verify in Google AI Studio that your project has no active billing, explicitly set `ALLOW_LIVE_API_CALLS=true` in local `.env`, and set a conservative local `MAX_API_BUDGET_INR` (`> 0` and `< 200`) alongside positive reference pricing (`> 0`). Missing, zero, or negative pricing is rejected on all request paths, including direct provider construction.

### 4. Zero-Spend Policy, Quota Safeguards & Limitations

- **Zero-Spend Policy & Local Budget Guard Limitations:**
  - Actual API expenditure to date is **₹0.00** (strict zero-spend operation). No billing activation, paid fallback models, or automatic provider switching exist in code.
  - Every request boundary validates finite, positive pricing and checks projected cost (estimated input + `max_output_tokens` headroom) against `MAX_API_BUDGET_INR` and the `< ₹200` ceiling.
  - **Honest Limitations:**
    - `estimate_tokens` (`ceil(chars / 4)`) is a local heuristic, and local cost calculations are estimates only.
    - A local budget guard **cannot verify** Google's billing configuration or independently prove that a Google account is enrolled in free-tier access.
    - A local state file is not tamper-proof; provider-side account controls remain authoritative.
    - Never treat local safeguards as a guarantee of zero billing; keep `ALLOW_LIVE_API_CALLS=false` unless free-tier status has been verified in Google AI Studio.
- **Gemini Quota Reset Behavior:**
  - **Gemini (`gemini-3.5-flash-lite`):** Local daily counters reset at **midnight US Pacific Time (`PST`/`PDT`, with DST transitions)**, matching Google's documented RPD reset boundary. Local defaults (`15` RPM, `500` RPD, `250,000` TPM, `TPD=0`) reflect observed dashboard/doc values as local caps, while Google's server-side limits remain authoritative.
- **Reservation Journal, Ambiguous Failures & Manual Resolution:**
  - Every request persists a UUID-identified reservation (`pending`) under thread + OS file lock before SDK dispatch (`total_spend_inr`, `tokens_today`, `recent_requests`).
  - Only failures conclusively preceding model inference (`401`/`403` auth, `404`/`400` client/model errors, `429` rate/quota rejections) mark `failed_before_dispatch` and release token/cost headroom.
  - Ambiguous failures (network timeouts, connection resets, provider 5xx, process interruptions) preserve the **full** reservation (`ambiguous` / `pending`) across restarts and daily rollovers without silent refunds or automatic retries.
  - Missing usage fields return `None` in `LLMResult` (never fabricated) while local accounting retains conservative bounds (`max(text_tokens, reserved_output_tokens)`).
  - **Manual Resolution Outcomes (idempotent, audit-preserved):**
    - `confirmed_consumed`: preserves recorded/known usage and cost (never erases or reduces spend, and rejects zero/invalid pricing).
    - `confirmed_not_consumed`: requires `--confirm` and a non-empty `--reason`; releases only that reservation while preserving original reservation fields and appending audit history.
    - `unknown`: keeps the reservation `ambiguous` without releasing tokens or spend.
- **Fail-Closed Quota State & Recovery CLI:**
  - Missing (after initialization), unreadable, malformed JSON, invalid-structure, model-mismatched, or relocated (`LLM_QUOTA_STATE_PATH` changed vs. `LLM_QUOTA_ANCHOR_PATH`) states **block requests** instead of silently resetting.
  - **Operator Inspection, Resolution & Recovery Commands:**
    ```powershell
    # Inspect pending or ambiguous reservations
    python -m part_b.quota_cli --inspect-unresolved

    # Deliberately resolve an ambiguous/pending reservation (idempotent; records audit trail)
    python -m part_b.quota_cli --resolve-id <reservation_id> --outcome confirmed_consumed --confirm --reason "verified_in_ai_studio"
    python -m part_b.quota_cli --resolve-id <reservation_id> --outcome confirmed_not_consumed --confirm --reason "verified_not_dispatched"
    python -m part_b.quota_cli --resolve-id <reservation_id> --outcome unknown --confirm --reason "awaiting_verification"

    # Deliberately reset corrupted/migrated state (backs up existing file first)
    python -m part_b.quota_cli --reset --confirm --reason "describe_reason"
    ```

### 5. Run Automated Tests (Zero API Spend)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Verified result: **216 passed, 0 failed, 0 skipped**.

### 6. Run Interactive Brew Buddy CLI

```powershell
.\.venv\Scripts\python.exe -m part_b.cli
```

- Supports multi-turn questions, `exit` / `quit`, empty-input re-prompting, and graceful `Ctrl+C` / `EOF` exits without exposing prompts, raw KB text, credentials, internal quota state, or tracebacks.
- With the default zero-spend configuration (`ALLOW_LIVE_API_CALLS=false`), off-topic or unsupported questions (`"Who won the IPL?"`, `"Do you sell gift cards?"`) return the deterministic fallback immediately (`0` API calls), while KB-backed questions display a safe explanation that live AI responses are currently disabled.

### 7. Run Reproducible Offline Evaluation

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval
```

Runs all 15 questions in `eval/questions.txt` through unmodified `part_b/baseline.py` and `BrewBuddyAssistant` (`part_b/assistant.py`), writing `eval/offline_comparison.json` and `eval/evaluation_report.md` with **0 live API calls** and **₹0.00 spend**.

### 8. Run a Single Gemini Smoke Test (Optional Manual Check)

```powershell
python -m part_b.smoke_test --provider gemini
```

*(Requires verified free-tier Gemini project and explicit `ALLOW_LIVE_API_CALLS=true` opt-in in local `.env`.)*

---

## Part B Evaluation Summary (`eval/offline_comparison.json`)

**Important:** No live Gemini API calls were executed (`live_api_calls_executed = 0`, **actual API spend = ₹0.00**). Measured offline metrics, heuristic estimates, controlled mocked checks, and unavailable live-API metrics are strictly separated below and in [eval/evaluation_report.md](eval/evaluation_report.md).

| Metric | Category | Baseline (`part_b/baseline.py`) | Optimized (`BrewBuddyAssistant`) | Delta |
|---|---|---:|---:|---:|
| Provider Calls (of 15 questions) | `[MEASURED]` | 15 / 15 | 14 / 15 | -1 call (`Q11` handled offline) |
| Avg KB Entries Sent / Query | `[MEASURED]` | 19.0 | 1.33 | -17.67 entries |
| Avg Input Prompt Chars / Query | `[MEASURED]` | 5141.27 | 1658.2 | **-67.75%** |
| Avg Local Non-Provider Elapsed Overhead | `[MEASURED]` | 0.49 ms | 0.17 ms | -0.320 ms |
| Retrieval Grounding Hit Rate | `[MEASURED]` | N/A (sends full KB) | 15 / 15 | Targeted top 0–3 entries |
| Avg Est. Input Tokens / Query (`ceil(chars/4)`) | `[ESTIMATE]` | 1286.0 | 415.07 | **-67.72%** |
| Est. Input Cost / 1,000 Qs (`₹27/1M` ref) | `[ESTIMATE]` | ₹34.7220 | ₹11.2069 | **-67.72%** (input-only) |
| Mocked Criteria Check (Grounded Parity) | `[MOCKED]` | 15 / 15 | 15 / 15 | Parity verified (pipeline check) |
| Mocked Criteria Check (Adversarial Drift) | `[MOCKED]` | 10 / 15 | 15 / 15 | +5 safety saves (`Q9–Q12`, `Q15`) |
| Actual Avg Input / Output Tokens | `[UNAVAILABLE]` | Unavailable offline | Unavailable offline | Live API disabled |
| Estimated Output Tokens | `[UNAVAILABLE]` | Unavailable offline | Unavailable offline | Not fabricated from mocks |
| Actual API / Network Latency (s) | `[UNAVAILABLE]` | Unavailable offline | Unavailable offline | Live API disabled |
| Real Gemini Good Answers (of 15) | `[UNAVAILABLE]` | Unavailable offline | Unavailable offline | Live API disabled |

- **Estimated Cost Formula (`[ESTIMATE]`):** `(avg_est_input_tokens * 1000 / 1_000_000) * 27.0` using `part_b.providers.quota.estimate_tokens` on the actual constructed prompts and `DEFAULT_PRICING_INR['gemini'].input_per_1m_inr = 27.0`. Output tokens and real total billed cost cannot be measured without live model responses.
- **Why Retrieval Optimization Helps:** Sending 0–3 targeted KB entries instead of all 19 JSON entries cuts input prompt size by **67.75%** (`-67.72%` estimated input tokens), eliminates unnecessary API calls on off-topic/weak unsupported queries (`Q11` and generic availability misses), and layers deterministic medical (`kb-003`) and order (`orders`) safety guards on top of grounded prompting.

---

## Known Limitations & Next Steps

### Current Limitations
- **No live Gemini measurements yet:** Actual Gemini token usage (`usage_metadata`), output token length, real network latency, and real LLM response accuracy/Hinglish fluency remain unmeasured while `ALLOW_LIVE_API_CALLS=false`.
- **Rule-based retrieval & safety boundaries:** `KeywordRetriever` uses deterministic English/Hinglish keyword rules rather than semantic embeddings, and `enforce_response_safety` checks deterministic English regex/rule patterns.
- **Part C not started:** `part_c/` currently holds empty scaffolding directories only.

### Next Steps
1. **Part C (Next Phase — Pending Approval):** Once explicitly approved (not yet started), implement the Order Tracking Support Tool (`part_c/data/` CSV datasets, Flask app, search by phone/order ID/AWB, customer order history, delayed shipment & multiple-open-ticket flags, editable suggested replies, and tests), plus README scaling notes for 1 lakh orders.
2. **Optional Live Gemini Verification:** If live API access is later opted in after verifying free-tier enrollment in Google AI Studio, run a single smoke test (`python -m part_b.smoke_test --provider gemini`) and live 15-question comparison to populate actual Gemini token/latency/accuracy numbers.
