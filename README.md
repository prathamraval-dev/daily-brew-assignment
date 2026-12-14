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

### Part B — Brew Buddy AI Customer Assistant `[Pending]`
- `[Pending]` Populated single-file knowledge base (`kb/knowledge_base.json`)
- `[Pending]` Baseline assistant implementation (preserved in purpose)
- `[Pending]` Lightweight keyword-based retrieval optimization
- `[Pending]` Modular AI provider integration
- `[Pending]` 15-question evaluation script and results (`eval/`)
- `[Pending]` Token usage and cost comparison (staying below ₹200)

### Part C — Order Tracking Support Tool `[Pending]`
- `[Pending]` CSV order and support dataset (`part_c/data/`)
- `[Pending]` Search orders by order ID, customer, or status
- `[Pending]` Customer order history view
- `[Pending]` Delayed shipment detection flags
- `[Pending]` Multiple open ticket detection flags
- `[Pending]` Suggested reply templates / generation for support agents
- `[Pending]` Flask backend and HTML/CSS/Vanilla JS frontend (`part_c/templates/`, `part_c/static/`)

### Testing & Evaluation `[Pending]`
- `[Pending]` `pytest` unit and integration tests under `tests/`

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
├── eval/                     # [Pending] 15-question eval & token/cost reports
├── kb/
│   └── knowledge_base.json   # [Pending content] Single JSON knowledge base
├── part_b/                   # [Pending] Brew Buddy AI assistant & baseline
├── part_c/                   # [Pending] Order Tracking Support Tool (Flask)
│   ├── data/                 # [Pending] CSV order data
│   ├── static/
│   │   ├── css/              # [Pending] Stylesheets
│   │   └── js/               # [Pending] Vanilla JavaScript
│   └── templates/            # [Pending] HTML templates
└── tests/                    # [Pending] pytest suite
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

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your local configuration (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

### 4. Run Tests `[Pending]`

Once tests are added under `tests/` in a later phase:

```powershell
pytest
```

### 5. Run Applications & Evaluation `[Pending]`

- `[Pending]` Run Part B baseline and optimized evaluation scripts
- `[Pending]` Start Part C Flask application
