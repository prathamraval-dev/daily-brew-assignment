# Daily Brew Assignment

Tech Intern Take-home Assignment for **Daily Brew**, a fictional Direct-to-Consumer (D2C) coffee company.

## Project Overview

This repository houses the documentation, configuration, and planned implementation for two customer-support engineering deliverables:

1. **Part B (Mandatory): Brew Buddy AI Customer Assistant** — A knowledge-base-backed customer assistant with a preserved baseline implementation, lightweight retrieval optimization, a 15-question evaluation suite, and token usage / cost comparison.
2. **Part C (Selected Track): Order Tracking Support Tool** — A Flask web application enabling support agents to search orders, review customer order history, inspect delayed shipment and multiple-open-ticket flags, and generate suggested replies.

> **Note:** Part A is an optional future stretch goal and is out of scope unless explicitly requested.

## Assignment Objectives

- Build a maintainable, low-cost, modular customer support assistant (**Part B**) using a single JSON knowledge base (`kb/knowledge_base.json`) and lightweight keyword-based retrieval initially.
- Preserve the original baseline implementation's purpose and compare baseline vs. optimized retrieval across a 15-question benchmark, tracking token usage and keeping total API expenditure under ₹200.
- Deliver a clean Flask + HTML/CSS/Vanilla JS Order Tracking Support Tool (**Part C**) backed by CSV order data.
- Maintain transparent engineering documentation (`DECISIONS.md`, `AI_NOTES.md`, `PROJECT_STATUS.md`, `AGENTS.md`).

## Planned Features

### Part B — Brew Buddy AI Customer Assistant
- Populated single-file knowledge base (`kb/knowledge_base.json`, 19 entries)
- Preserved baseline assistant implementation (`part_b/baseline.py`)
- Modular Google Gemini provider adapter with quota and budget safeguards (`part_b/providers/`)
- Single-provider smoke test (`part_b/smoke_test.py`)
- 15-question benchmark dataset (`eval/questions.txt`, `eval/expected.md`)
- `[Pending]` Lightweight keyword-based retrieval optimization (`part_b/retrieval.py`)
- `[Pending]` Optimized assistant (`part_b/assistant.py`)
- `[Pending]` Baseline vs. optimized 15-question benchmark run and token/cost comparison (`eval/`)

### Part C — Order Tracking Support Tool `[Pending]`
- `[Pending]` CSV order and support dataset (`part_c/data/`)
- `[Pending]` Search orders by order ID, customer, or status
- `[Pending]` Customer order history view
- `[Pending]` Delayed shipment detection flags
- `[Pending]` Multiple open ticket detection flags
- `[Pending]` Suggested reply templates / generation for support agents
- `[Pending]` Flask backend and HTML/CSS/Vanilla JS frontend (`part_c/templates/`, `part_c/static/`)

### Testing & Evaluation
- Automated unit tests for Part B provider configuration, quota guards, and error handling (`tests/test_providers.py`, mocked with zero API spend)
- `[Pending]` End-to-end 15-question evaluation run and Part C tests

## Proposed Architecture

```text
daily-brew-assignment/
├── .env.example              # Environment variable placeholders
├── .gitignore                # Git ignore rules
├── AGENTS.md                 # AI coding agent instructions and standards
├── AI_NOTES.md               # AI mistakes & independent decision log
├── DECISIONS.md              # Architectural decisions and rationale
├── PROJECT_STATUS.md         # Phase-by-phase progress tracker
├── README.md                 # Project overview and setup guide
├── requirements.txt          # Minimal Python dependencies
├── ai-logs/                  # AI session logs
├── eval/                     # 15-question eval dataset (`questions.txt`, `expected.md`)
├── kb/
│   └── knowledge_base.json   # Single JSON knowledge base (19 entries)
├── part_b/                   # Brew Buddy AI assistant & providers
│   ├── baseline.py           # Preserved baseline script wired to configured provider
│   ├── smoke_test.py         # Single-prompt provider verification CLI
│   ├── quota_cli.py          # Operator CLI for quota journal inspection/reset/resolution
│   ├── assistant.py          # [Pending] Optimized assistant
│   ├── retrieval.py          # [Pending] Keyword-based retrieval
│   └── providers/            # Modular Gemini adapter, factory, config, quota journal
├── part_c/                   # [Pending] Order Tracking Support Tool (Flask)
│   ├── data/                 # [Pending] CSV order data
│   ├── static/
│   │   ├── css/              # [Pending] Stylesheets
│   │   └── js/               # [Pending] Vanilla JavaScript
│   └── templates/            # [Pending] HTML templates
└── tests/                    # pytest suite (`test_providers.py`)
```

See [DECISIONS.md](DECISIONS.md) for the rationale behind key architectural choices.

## Initial Setup Instructions

### Prerequisites

- Python 3.10+ (tested environment: Python 3.13)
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

Copy `.env.example` to `.env` and fill in your local Gemini API key (never commit `.env` or share secrets):

```powershell
Copy-Item .env.example .env
```

Active provider configuration in `.env` (only Google Gemini is permitted):
- **Provider:** `LLM_PROVIDER=gemini`
- **Model ID:** `GEMINI_MODEL=gemini-3.5-flash-lite`
- **API Key:** `GEMINI_API_KEY=<your-local-key>`

**Explicit Live-Request Opt-In:**
- Live API requests are **disabled by default** (`ALLOW_LIVE_API_CALLS=false` and `MAX_API_BUDGET_INR=0`).
- Before running any live call, you must independently verify in Google AI Studio that your project has no active billing, explicitly set `ALLOW_LIVE_API_CALLS=true` in local `.env`, and set a conservative local `MAX_API_BUDGET_INR` (`> 0` and `< 200`) alongside positive reference pricing (`> 0`). Missing, zero, or negative pricing is rejected on all request paths, including direct provider construction.

### 4. Zero-Spend Policy, Quota Safeguards & Limitations

- **Zero-Spend Policy & Local Budget Guard Limitations:**
  - The user's policy is **zero API spend**. No billing activation, paid fallback models, or automatic provider switching exist in code.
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
- **Known Limitations:** Live API smoke tests have not been executed yet; automated tests use mocked SDK clients and consume zero quota. Retrieval, optimized prompting, and Part C are not yet implemented.

### 5. Run Automated Tests (Zero API Spend)

```powershell
pytest -v
```

### 6. Run a Single Gemini Smoke Test (Optional Manual Check)

```powershell
python -m part_b.smoke_test --provider gemini
```

### 7. Run Applications & Benchmark `[Pending]`

- `[Pending]` Run Part B baseline and optimized 15-question evaluation scripts
- `[Pending]` Start Part C Flask application
