# Daily Brew Assignment

Tech Intern Take-home Assignment for **Daily Brew**, a fictional Direct-to-Consumer (D2C) coffee company.

## Project Overview

This repository houses the completed **Part B (Brew Buddy AI Customer Assistant)** implementation and offline evaluation, alongside the completed **Part C (Order Tracking Support Tool)**:

1. **Part B (Mandatory — Complete Offline Checkpoint `0478f0f`):** A knowledge-base-backed customer assistant (`part_b/`) preserving the original full-KB baseline (`part_b/baseline.py`), lightweight deterministic keyword retrieval (`part_b/retrieval.py`), grounded prompt & safety enforcement (`part_b/assistant.py`), an interactive terminal CLI (`part_b/cli.py`), a modular Google Gemini adapter with strict zero-spend safeguards (`part_b/providers/`), and a reproducible offline baseline-vs-optimized evaluation (`eval/`).
2. **Part C (Selected Track — Complete Offline Verified):** Internal Order Tracking Support Tool (`part_c/`) featuring a reproducible synthetic CSV dataset (`1,000` orders, `143` tickets), an indexed SQLite storage and domain service layer, and a responsive Flask + HTML/CSS/Vanilla JS support dashboard with customer order search, open-ticket triage, delayed-shipment and multi-open-ticket flags, and editable draft replies.

> **Note:** Part A is an optional future stretch goal and is out of scope unless explicitly requested.

## Assignment Objectives

- Build a maintainable, low-cost, modular customer support assistant (**Part B**) using a single JSON knowledge base (`kb/knowledge_base.json`) and lightweight deterministic keyword retrieval (`part_b/retrieval.py`).
- Preserve the original baseline implementation's interface and purpose (`part_b/baseline.py`) and compare baseline vs. optimized retrieval across the 15-question benchmark (`eval/questions.txt`, `eval/expected.md`) while keeping actual API expenditure at **₹0.00** (strictly below the ₹200 assignment ceiling).
- Deliver a clean Flask + HTML/CSS/Vanilla JS Order Tracking Support Tool (**Part C**) backed by reproducible CSV datasets (`part_c/data/`) and indexed SQLite storage (`part_c/db.py`).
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

### Part C — Order Tracking Support Tool (Complete — Offline Verified)
- Deterministic synthetic CSV generator (`part_c/generate_data.py`) producing `1,000` orders (`part_c/data/orders.csv`) and `143` support tickets (`part_c/data/tickets.csv`), preserving the 4 original starter orders (`DB10231`–`DB10234`) and 2 starter tickets (`T501`–`T502`) verbatim
- Built-in `sqlite3` database layer (`part_c/db.py`) with CSV schema validation, transactional rebuild/import, and lookup indexes (`orders` primary key `order_id`, `idx_orders_awb`, `idx_orders_phone_created`, `idx_orders_status_created`, `idx_tickets_phone_status_created`, `idx_tickets_status_created`)
- Separated domain and dashboard services (`part_c/services/orders.py`, `part_c/services/tickets.py`, `part_c/services/dashboard.py`) for phone normalization (`+91`, `0`, spaces, dashes), newest-first customer order lookup, `> 7` day `shipped` flagging (`created_at` proxy), latest-order association, `> 1` open-ticket customer detection, and deterministic suggested reply drafts
- Flask application factory and routes (`part_c/app.py`: `GET /`, `GET /api/search`, `GET /api/tickets`) with input validation, Jinja2 autoescaping, security headers (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`), and graceful `503` error handling
- Responsive HTML/CSS/Vanilla JS support dashboard (`part_c/templates/index.html`, `part_c/static/css/styles.css`, `part_c/static/js/app.js`) with summary cards, phone/order ID/AWB search, ticket queue filters, editable reply `<textarea>` drafts, draft reset, and copy-to-clipboard buttons

### Testing & Evaluation
- **Automated offline suite (`pytest -v`):** **262 passed, 0 failed, 0 skipped** across Part B (`tests/test_assistant.py`, `tests/test_cli.py`, `tests/test_eval.py`, `tests/test_providers.py`, `tests/test_retrieval.py`, `tests/test_safety_quality.py`) and Part C (`tests/test_part_c_data.py`, `tests/test_part_c_db_services.py`, `tests/test_part_c_app.py`), with zero live API calls and **₹0.00** actual API spend.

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
├── part_c/                         # Order Tracking Support Tool (CSV -> SQLite -> Flask UI)
│   ├── __init__.py                 # Package marker
│   ├── app.py                      # Flask application factory & routes (create_app)
│   ├── db.py                       # SQLite schema, indexes & idempotent CSV import
│   ├── generate_data.py            # Deterministic synthetic CSV dataset generator
│   ├── data/
│   │   ├── orders.csv              # 1,000 orders (4 starter rows + 996 synthetic rows)
│   │   └── tickets.csv             # 143 tickets (2 starter rows + 141 synthetic rows)
│   ├── services/
│   │   ├── __init__.py             # Services package marker
│   │   ├── dashboard.py            # Read-only dashboard summary counts & JSON serializers
│   │   ├── orders.py               # Phone normalization, order search & delay detection
│   │   └── tickets.py              # Open ticket triage, multi-open flags & draft replies
│   ├── static/
│   │   ├── css/
│   │   │   └── styles.css          # Coffee-commerce dashboard stylesheet
│   │   └── js/
│   │       └── app.js              # Vanilla JS draft-edit & clipboard handlers
│   └── templates/
│       └── index.html              # Responsive Jinja2 support dashboard template
└── tests/                          # Offline pytest suite (262 tests)
    ├── test_assistant.py
    ├── test_cli.py
    ├── test_eval.py
    ├── test_part_c_app.py
    ├── test_part_c_data.py
    ├── test_part_c_db_services.py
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

Verified result: **262 passed, 0 failed, 0 skipped** across Part B (`216` tests) and Part C (`46` tests).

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

### 9. Part C — Order Tracking Support Tool Usage

#### Generate Reproducible CSV Datasets

Regenerate `part_c/data/orders.csv` (`1,000` rows) and `part_c/data/tickets.csv` (`143` rows) using the fixed default seed (`20261126`):

```powershell
.\.venv\Scripts\python.exe -m part_c.generate_data
```

#### Initialize / Rebuild SQLite Database

Create or refresh the runtime SQLite database (`part_c/data/support.db`, excluded from Git via `.gitignore`) from the source CSVs:

```powershell
.\.venv\Scripts\python.exe -c "from part_c.db import init_db; print(init_db())"
```

*(Running the Flask app also automatically initializes `part_c/data/support.db` if the tables do not yet exist or are empty.)*

#### Launch the Flask Support Dashboard

```powershell
.\.venv\Scripts\python.exe -m part_c.app
```

Open `http://127.0.0.1:5000` in your browser.

#### Dashboard Features, Search Capabilities & Routes

- **Dashboard Summary Cards:** Total orders (`1,000`), open tickets (`81`), delayed shipped orders (`252`, flagged at `DATASET_REFERENCE_TIME = 2026-12-15T18:00:00`), and customers with `> 1` open ticket (`15`).
- **Search (`GET /?q=...` and `GET /api/search?q=...`):** Accepts customer phone numbers (normalizing `+91`, leading `0`, spaces, dashes, and parentheses to 10 digits), order IDs (e.g., `DB10231`), or AWBs (e.g., `DL883201`). Any match resolves the customer and displays **all** of that customer's orders sorted newest first (`created_at DESC, order_id DESC`), with clear empty and no-results states.
- **Open Ticket Triage (`GET /?filter=...` and `GET /api/tickets`):** Lists open support tickets newest first alongside the customer's latest associated order (handling customers with zero matching orders gracefully), highlights `Multiple Open Tickets` and `Delayed Shipped (>7d created_at)` flags, and supports filtering by `all`, `multi_open`, or `delayed`.
- **Editable Draft Replies:** Each open ticket renders an editable `<textarea>` pre-filled with a status-appropriate draft (`packed`, `shipped`, `delivered`, `returned`, or unmatched-order fallback), a **Copy Reply** button, and a **Reset Draft** button.

---

## Scaling Part C Order Search to 100,000 Orders

For 100,000 order rows, linear full-table scans in CSV or unindexed SQL would examine up to 100,000 rows per search. The Part C SQLite schema in `part_c/db.py` addresses all primary support lookups using B-tree indexes and index-preserving exact-match queries:

- **`orders(order_id)` (`PRIMARY KEY`):** Direct `WHERE order_id = ?` lookups traverse a B-tree index in `O(log N)` steps (instead of scanning 100k rows). Search inputs are uppercased in Python before querying so SQL expressions never wrap the column in `UPPER(order_id)`, keeping the B-tree index active.
- **`idx_orders_awb` on `orders(awb)`:** Supports `WHERE awb = ? AND awb != ''` AWB lookups in `O(log N)` without scanning unrelated orders, while skipping empty AWBs on unshipped `packed` orders cleanly.
- **`idx_orders_phone_created` on `orders(customer_phone, created_at DESC)`:** Serves customer history queries (`WHERE customer_phone = ? ORDER BY created_at DESC, order_id DESC`) directly from the index in `O(log N + k)` time for a customer's `k` orders. Because `created_at DESC` is indexed under `customer_phone`, SQLite returns the customer's newest-first order history without a large sort pass.
- **`idx_orders_status_created` on `orders(status, created_at)`:** Accelerates filtering shipped orders when counting or scanning delayed shipments across 100k rows.
- **`idx_tickets_status_created` on `tickets(status, created_at DESC, ticket_id DESC)` & `idx_tickets_phone_status_created` on `tickets(customer_phone, status, created_at)`:** Let `list_open_tickets` filter `status = 'open'` and return tickets newest-first directly from the index without a temporary B-tree sort, while speeding up per-customer open-ticket counts.

### When SQLite Is Sufficient vs. When PostgreSQL Is Preferable

- **When SQLite is sufficient:** For an internal support desk handling ~100,000 orders (`tens of MB` on disk, shallow B-tree depth) with read-heavy lookups and occasional batch CSV/ETL imports on a single host, SQLite with proper B-tree indexes is sufficient and keeps deployment dependency-free. At 100k+ rows in production UI usage, adding pagination on open tickets and enabling SQLite WAL mode (`PRAGMA journal_mode=WAL`) further prevents readers from blocking periodic refreshes.
- **When PostgreSQL is preferable:** Move to PostgreSQL (or another client-server RDBMS) if the support tool needs **high-concurrency writes** (many agents updating ticket statuses/notes or live order webhooks streaming updates continuously across multiple gunicorn/application containers, where SQLite's file-level write lock serializes writes), **multi-host horizontal scaling** without shared local disk, **partial/fuzzy substring or trigram search** (`pg_trgm`) on customer names/items, or **strict relational constraints and audit tables** shared across multiple services.

---

## Known Limitations & Next Steps

### Current Limitations
- **No live Gemini measurements yet (Part B):** Actual Gemini token usage (`usage_metadata`), output token length, real network latency, and real LLM response accuracy/Hinglish fluency remain unmeasured while `ALLOW_LIVE_API_CALLS=false`.
- **Rule-based retrieval & safety boundaries (Part B):** `KeywordRetriever` uses deterministic English/Hinglish keyword rules rather than semantic embeddings, and `enforce_response_safety` checks deterministic English regex/rule patterns.
- **`created_at` proxy for delayed shipments (Part C):** `orders.csv` contains order creation timestamps (`created_at`) rather than a `shipped_at` dispatch timestamp. Delayed shipment detection (`status == "shipped"` and `> 7` days old) therefore uses `created_at` as an age proxy and does not measure confirmed courier transit duration.
- **Unavailable refund status (Part C):** The CSV/SQLite schema contains no refund-status field, so returned-order drafts instruct support staff to verify refund status rather than claiming whether a refund has or has not been processed.
- **Copy-only draft replies (Part C):** Suggested replies are editable, copy-only drafts in `<textarea>` controls; automatic email or WhatsApp message delivery is intentionally unimplemented.
- **No live headless-browser UI run in offline pytest:** Part C UI templates, XSS escaping, security headers, and route responses were tested via Flask's test client and local WSGI smoke requests; interactive browser clipboard events were verified by inspection and JS DOM-safety checks rather than an automated browser run.

### Next Steps
1. **Manual Browser Verification (Part C):** Launch `.\.venv\Scripts\python.exe -m part_c.app` and verify the dashboard in a local browser at `http://127.0.0.1:5000` before final submission/commit.
2. **Optional Live Gemini Verification (Part B):** If live API access is later opted in after verifying free-tier enrollment in Google AI Studio, run a single smoke test (`python -m part_b.smoke_test --provider gemini`) and live 15-question comparison to populate actual Gemini token/latency/accuracy numbers.
