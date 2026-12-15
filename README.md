# Daily Brew Assignment

Tech Intern Take-home Assignment for **Daily Brew**, a fictional Direct-to-Consumer (D2C) coffee company.

## Project Overview

This repository houses the completed **Part B (Brew Buddy AI Customer Assistant)** implementation and offline evaluation, alongside the completed **Part C (Order Tracking Support Tool)**:

1. **Part B (Mandatory — Complete Offline Checkpoint `0478f0f`):** A knowledge-base-backed customer assistant (`part_b/`) preserving the original full-KB baseline (`part_b/baseline.py`), lightweight deterministic keyword retrieval (`part_b/retrieval.py`), grounded prompt & safety enforcement (`part_b/assistant.py`), an interactive terminal CLI (`part_b/cli.py`), a modular Google Gemini adapter with strict zero-spend safeguards (`part_b/providers/`), and a reproducible offline baseline-vs-optimized evaluation (`eval/`).
2. **Part C (Selected Track — Complete Offline Verified):** Internal Order Tracking Support Tool (`part_c/`) featuring a reproducible synthetic CSV dataset (`1,000` orders, `143` tickets), an indexed SQLite storage and domain service layer, and a responsive Flask + HTML/CSS/Vanilla JS support dashboard with customer order search, open-ticket triage, delayed-shipment and multi-open-ticket flags, and editable draft replies.

> **Note:** Part A is an optional future stretch goal and is out of scope unless explicitly requested.

Demo Video : https://drive.google.com/file/d/1VtxXQ2CrCD0uDrDD7yyRMbo0LHN8tt7H/view?usp=sharing

## Assignment Objectives

- Build a maintainable, low-cost, modular customer support assistant (**Part B**) using a single JSON knowledge base (`kb/knowledge_base.json`) and lightweight deterministic keyword retrieval (`part_b/retrieval.py`).
- Preserve the original baseline implementation's interface and purpose (`part_b/baseline.py`) and compare baseline vs. optimized retrieval across the 15-question benchmark (`eval/questions.txt`, `eval/expected.md`) while keeping actual API expenditure at **₹0.00** (strictly below the ₹200 assignment ceiling).
- Deliver a clean Flask + HTML/CSS/Vanilla JS Order Tracking Support Tool (**Part C**) backed by reproducible CSV datasets (`part_c/data/`) and indexed SQLite storage (`part_c/db.py`).
- Maintain transparent engineering documentation ([DECISIONS.md](DECISIONS.md), [AI_NOTES.md](AI_NOTES.md), [PROJECT_STATUS.md](PROJECT_STATUS.md), [AGENTS.md](AGENTS.md), and [ai-logs/](ai-logs/)).

## Implemented & Planned Features

### Part B — Brew Buddy AI Customer Assistant (Complete — Offline & Live Gemini Verified)
- Single-file knowledge base (`kb/knowledge_base.json`, 19 entries: 5 supplied facts + 14 fictional Daily Brew entries)
- Preserved baseline assistant implementation (`part_b/baseline.py`)
- Modular Google Gemini provider adapter with quota, reservation journal, and zero-spend guards (`part_b/providers/`)
- Single-provider smoke test CLI (`part_b/smoke_test.py`) and quota journal recovery CLI (`part_b/quota_cli.py`)
- Lightweight deterministic keyword-based retrieval optimization (`part_b/retrieval.py`, max 3 entries, Hinglish & medical-intent aware, unsupported commercial-catalog & weak-match guards)
- Optimized assistant (`part_b/assistant.py`) with grounded prompting, no-match/weak-match short-circuits, and deterministic medical/order post-response safety guards
- Interactive terminal chat CLI (`part_b/cli.py` via `python -m part_b.cli`) with secret-free error handling and sanitized diagnostic logs
- 15-question benchmark dataset (`eval/questions.txt`, `eval/expected.md`), reproducible offline evaluation (`eval/run_eval.py`, `eval/offline_comparison.json`), and live Gemini Free Tier evaluation (`eval/run_live_eval.py`, `eval/live_comparison.json`, `eval/evaluation_report.md`)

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
├── run.bat                         # Windows launcher (venv setup, deps & menu)
├── run.command                     # macOS launcher (venv setup, deps & menu)
├── run.sh                          # Linux launcher (venv setup, deps & menu)
├── ai-logs/                        # Antigravity & Codex collaboration logs / summaries
│   ├── antigravity/                # Implementation logs & reconstructed milestone summaries
│   └── codex/                      # Independent review logs & reconstructed review summary
├── eval/                           # 15-question benchmark, offline & live harnesses/reports
│   ├── __init__.py                 # Evaluation package marker
│   ├── questions.txt               # 15 official evaluation questions (Q1–Q15)
│   ├── expected.md                 # Expected-answer criteria for Q1–Q15
│   ├── run_eval.py                 # Reproducible offline Baseline vs. Optimized harness
│   ├── run_live_eval.py            # Paced live Gemini Free Tier benchmark runner
│   ├── offline_comparison.json     # Preserved offline prompt/estimate comparison
│   ├── live_comparison.json        # Actual live Gemini Free Tier usage & answers
│   └── evaluation_report.md        # Consolidated live + offline evaluation report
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

### Quick-Start Cross-Platform Launchers

Use the root launcher for your OS to detect Python 3, create `.venv` if needed, install `requirements.txt` when missing, and open a menu for **Part C dashboard**, **Part B CLI**, or **Automated tests**:

- **Windows:** `.\run.bat` (or double-click `run.bat`)
- **Linux:** `chmod +x run.sh && ./run.sh`
- **macOS:** `chmod +x run.command && ./run.command` (or double-click `run.command` after granting execute permission)

### Manual Setup (Virtual Environment & Dependencies)

1. **Create and activate a virtual environment**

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

2. **Install dependencies**

   ```powershell
   pip install -r requirements.txt
   ```

---

### Running Automated Tests & Offline Evaluation (Zero API Spend)

- **Full automated test suite (`pytest -v`):**

  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```

  Verified result: **262 passed, 0 failed, 0 skipped** across Part B (`216` tests) and Part C (`46` tests), using mocked LLM providers and temporary SQLite databases with **0 live API calls** and **₹0.00 spend**.

- **Reproducible Part B offline evaluation harness:**

  ```powershell
  .\.venv\Scripts\python.exe -m eval.run_eval
  ```

  Runs all 15 questions in `eval/questions.txt` through unmodified `part_b/baseline.py` and `BrewBuddyAssistant` (`part_b/assistant.py`), writing `eval/offline_comparison.json` and `eval/evaluation_report.md` with **0 live API calls** and **₹0.00 spend**.

---

### Running Part B — Brew Buddy AI Customer Assistant

1. **Configure Environment Variables (Optional Live Opt-In Only)**

   Live API requests are **disabled by default** (`ALLOW_LIVE_API_CALLS=false` and `MAX_API_BUDGET_INR=0`). Offline tests, `eval.run_eval`, and no-match CLI queries run with **0 live API calls** and **₹0.00 spend**.

   To prepare an optional manual live Gemini test, copy `.env.example` to `.env` (never commit `.env` or share secrets):

   ```powershell
   Copy-Item .env.example .env
   ```

   Active provider settings in `.env` (Google Gemini only):
   - `LLM_PROVIDER=gemini`
   - `GEMINI_MODEL=gemini-3.5-flash-lite`
   - `GEMINI_API_KEY=<your-local-key>`

   Before enabling live calls, verify in Google AI Studio that your project has no active billing, set `ALLOW_LIVE_API_CALLS=true`, and set a conservative `MAX_API_BUDGET_INR` (`> 0` and `< 200`) alongside positive reference pricing (`> 0`). Missing, zero, or negative pricing is rejected on all request paths, including direct provider construction.

2. **Launch Interactive Brew Buddy CLI**

   ```powershell
   .\.venv\Scripts\python.exe -m part_b.cli
   ```

   - Supports multi-turn questions, `exit` / `quit`, empty-input re-prompting, and graceful `Ctrl+C` / `EOF` exits without exposing prompts, raw KB text, credentials, internal quota state, or tracebacks.
   - Under default zero-spend configuration (`ALLOW_LIVE_API_CALLS=false`), off-topic or unsupported questions (`"Who won the IPL?"`, `"Do you sell gift cards?"`) return the deterministic fallback immediately (`0` API calls), while KB-backed questions explain safely that live AI responses are disabled.

3. **Zero-Spend Policy, Quota Safeguards & Operator CLI**

   - **Local Budget Guard Limitations:** `estimate_tokens` (`ceil(chars / 4)`) and cost estimates are local heuristics; local state files are not tamper-proof; and local code **cannot verify** Google's billing configuration or prove free-tier enrollment. Provider-side account controls remain authoritative.
   - **Gemini Quota Reset Window:** Local daily counters reset at **midnight US Pacific Time (`PST`/`PDT` with DST transitions)** (`15` RPM, `500` RPD, `250,000` TPM local defaults).
   - **Reservation Journal & Ambiguous Failures:** Every request persists a UUID reservation (`pending`) under thread + OS file locks before SDK dispatch. Only pre-inference client/auth/rate rejections (`400`/`401`/`403`/`404`/`429`) release headroom automatically; network/5xx/interrupted failures remain `ambiguous` across restarts without silent refunds. Missing usage fields return `None` in `LLMResult`.
   - **Fail-Closed State & Operator Commands:** Missing (post-init), malformed, model-mismatched, or relocated (`LLM_QUOTA_STATE_PATH` vs. `LLM_QUOTA_ANCHOR_PATH`) states block requests until inspected or deliberately recovered:

     ```powershell
     # Inspect pending or ambiguous reservations
     python -m part_b.quota_cli --inspect-unresolved

     # Resolve an ambiguous reservation (idempotent; audit-preserved; positive pricing kept on consumed)
     python -m part_b.quota_cli --resolve-id <reservation_id> --outcome confirmed_consumed --confirm --reason "verified_in_ai_studio"
     python -m part_b.quota_cli --resolve-id <reservation_id> --outcome confirmed_not_consumed --confirm --reason "verified_not_dispatched"
     python -m part_b.quota_cli --resolve-id <reservation_id> --outcome unknown --confirm --reason "awaiting_verification"

     # Reset corrupted/migrated state (backs up existing file first)
     python -m part_b.quota_cli --reset --confirm --reason "describe_reason"

     # Optional single live Gemini smoke check (only when ALLOW_LIVE_API_CALLS=true)
     python -m part_b.smoke_test --provider gemini
     ```

---

### Running Part C — Order Tracking Support Tool

1. **Generate Reproducible CSV Datasets (Optional — Pre-Generated in `part_c/data/`)**

   Regenerate `part_c/data/orders.csv` (`1,000` rows) and `part_c/data/tickets.csv` (`143` rows) using the fixed default seed (`20261126`):

   ```powershell
   .\.venv\Scripts\python.exe -m part_c.generate_data
   ```

2. **Initialize / Rebuild SQLite Database (Optional — Auto-Initialized by Dashboard)**

   Create or refresh the runtime SQLite database (`part_c/data/support.db`, excluded from Git via `.gitignore`) from the source CSVs:

   ```powershell
   .\.venv\Scripts\python.exe -c "from part_c.db import init_db; print(init_db())"
   ```

3. **Launch the Flask Support Dashboard**

   ```powershell
   .\.venv\Scripts\python.exe -m part_c.app
   ```

   Open `http://127.0.0.1:5000` in your browser.

4. **Dashboard Features, Search Capabilities & Routes**

   - **Dashboard Summary Cards:** Total orders (`1,000`), open tickets (`81`), delayed shipped orders (`252`, flagged at `DATASET_REFERENCE_TIME = 2026-12-15T18:00:00`), and customers with `> 1` open ticket (`15`).
   - **Search (`GET /?q=...` and `GET /api/search?q=...`):** Accepts customer phone numbers (normalizing `+91`, leading `0`, spaces, dashes, and parentheses to 10 digits), order IDs (e.g., `DB10231`), or AWBs (e.g., `DL883201`). Any match resolves the customer and displays **all** of that customer's orders sorted newest first (`created_at DESC, order_id DESC`), with clear empty and no-results states.
   - **Open Ticket Triage (`GET /?filter=...` and `GET /api/tickets`):** Lists open support tickets newest first alongside the customer's latest associated order (handling customers with zero matching orders gracefully), highlights `Multiple Open Tickets` and `Delayed Shipped (>7d created_at)` flags, and supports filtering by `all`, `multi_open`, or `delayed`.
   - **Editable Draft Replies:** Each open ticket renders an editable `<textarea>` pre-filled with a status-appropriate draft (`packed`, `shipped`, `delivered`, `returned`, or unmatched-order fallback), a **Copy Reply** button, and a **Reset Draft** button.

---

## Assignment Step 5: Baseline vs. Optimized Comparison (Live Gemini & Offline)

Both evaluation artifacts are preserved under `eval/`:

1. **Live Gemini Free Tier Benchmark ([eval/live_comparison.json](eval/live_comparison.json)):** Executed on `2026-12-15` using **`gemini-3.5-flash-lite`** (`Free Tier` verified in Google AI Studio; `5.0s` RPM pacing; `MAX_API_BUDGET_INR=5.0`).
   - Across initial and `--resume` passes, **`32` live requests** were attempted (`30` succeeded, `2` failed, `0` `429` quota errors): **`16` Baseline attempts** (`15` succeeded + `1` transient HTTP `503` on initial `Q3`) and **`16` Optimized attempts** (`14` final saved live calls + `1` duplicate `Q1` call before fixing a logger `AttributeError` = `15` succeeded, plus `1` transient HTTP `503` on initial `Q5`; `Q11` skipped offline).
   - Token counts and request latencies below are **actual measured provider values** (`usage_metadata` + SDK timing). Estimated cost per 1,000 questions is a **PAYG reference estimate** (`₹27.0 / 1M` input + `₹225.0 / 1M` output); provider-reported billed INR is unavailable from the API (`expected ₹0.00` on verified Free Tier).

| Metric | Baseline (`part_b/baseline.py`) | Optimized (`BrewBuddyAssistant`) | Delta / Notes |
|---|---:|---:|---|
| Average input tokens/question `[ACTUAL]` | 1,476.33 | 341.20 | **-76.89%** (`365.57` per live call) |
| Average output tokens/question `[ACTUAL]` | 39.53 | 47.73 | +20.74% (`51.14` per live call) |
| Average total tokens/question `[ACTUAL]` | 1,515.87 | 388.93 | **-74.34%** (`22,738` vs. `5,834` total tokens) |
| Average latency/question `[ACTUAL]` | 10.591 s | 3.407 s | **-67.83%** (`3.650 s` per live call) |
| Estimated cost per 1,000 questions `[PAYG REF ESTIMATE]` | ₹48.7552 | ₹19.9517 | **-59.08%** (Free Tier actual expected ₹0.00; provider invoice unavailable) |
| Good answers out of 15 `[EVALUATED]` | 13 / 15 | 15 / 15 | Baseline failed `Q11` (off-topic) & `Q15` (re-asked `DB10452`) |
| Successful requests `[ACTUAL]` | 15 (of 16 attempts) | 15 (`14` final saved + `1` duplicate `Q1`; `Q11` offline) | `30` total succeeded across initial + `--resume` runs |
| Failed requests `[ACTUAL]` | 1 (`503` on initial Q3) | 1 (`503` on initial Q5) | `2` transient `503` errors resolved cleanly via `--resume` (`32` total attempts) |

2. **Preserved Offline Evaluation ([eval/offline_comparison.json](eval/offline_comparison.json)):** Zero-API-call deterministic baseline (`.\.venv\Scripts\python.exe -m eval.run_eval`, `live_api_calls_executed = 0`, `₹0.00` spend) comparing prompt size (`5141.27` vs. `1658.2` avg chars, **-67.75%**), estimated input tokens (`1286.0` vs. `415.07`, **-67.72%**), local non-provider elapsed overhead (`0.49 ms` vs. `0.17 ms` — excluding model calls), and mocked pipeline/safety parity (`15/15` vs. `10/15` under adversarial drift). See [eval/evaluation_report.md](eval/evaluation_report.md) for the complete breakdown.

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

## Known Limitations & Future Improvements

### Current Limitations
- **Provider API billing verification limit (Part B):** The Gemini API returns token counts (`prompt_token_count`, `candidates_token_count`) rather than billed invoice amounts, so Free Tier `₹0.00` spending rests on manual Google AI Studio verification while cost-per-1,000 figures use published PAYG reference rates as an estimate.
- **Transient Free Tier latency variance (Part B):** Live Gemini runs experienced two transient HTTP `503` high-demand responses (`Baseline Q3`, `Optimized Q5`) and latency spikes up to `66.608 s` (`Baseline Q5`), resolved via `--resume` without modifying questions or prompts.
- **Rule-based retrieval & safety boundaries (Part B):** `KeywordRetriever` uses deterministic English/Hinglish keyword rules rather than semantic embeddings, and `enforce_response_safety` checks deterministic English regex/rule patterns.
- **`created_at` proxy for delayed shipments (Part C):** `orders.csv` contains order creation timestamps (`created_at`) rather than a `shipped_at` dispatch timestamp. Delayed shipment detection (`status == "shipped"` and `> 7` days old) therefore uses `created_at` as an age proxy and does not measure confirmed courier transit duration.
- **Unavailable refund status (Part C):** The CSV/SQLite schema contains no refund-status field, so returned-order drafts instruct support staff to verify refund status rather than claiming whether a refund has or has not been processed.
- **Copy-only draft replies (Part C):** Suggested replies are editable, copy-only drafts in `<textarea>` controls; automatic email or WhatsApp message delivery is intentionally unimplemented.
- **Automated headless-browser UI suite not included:** Part C routes, summary counts, XSS escaping, and response structure are verified via Flask's test client and local WSGI requests, while interactive browser clipboard copy behavior is verified manually in a browser.

### Future Improvements
1. **Multi-Turn Live Stress Testing (Part B):** Expand live evaluation beyond the 15 official questions to cover unseen Hinglish phrasings and multi-turn edge cases once rate-limit headroom allows.
2. **Richer Order Tracking Schema (Part C):** Add explicit `shipped_at` and `refund_status` fields to upstream order exports so delayed-shipment flags measure true transit duration and `returned` drafts reflect verified refund state.
3. **100k+ UI Pagination & Multi-Writer Upgrade (Part C):** Add pagination to the open-ticket queue, enable SQLite WAL mode for concurrent reads, or migrate to PostgreSQL when concurrent staff write operations or live order webhooks outgrow single-file SQLite.
