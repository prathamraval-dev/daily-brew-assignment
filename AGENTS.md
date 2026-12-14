# Agent Instructions

This file defines project context, architectural rules, coding conventions, and operational instructions for AI coding agents working in the **Daily Brew** take-home assignment repository.

## 1. Project Overview

**Daily Brew** is a fictional Direct-to-Consumer (D2C) coffee company. This repository contains a Tech Intern Take-home Assignment with two in-scope deliverables:

- **Part B (Mandatory) — Brew Buddy AI Customer Assistant**:
  - Structured knowledge base (`kb/knowledge_base.json`)
  - Baseline implementation (preserved in purpose and behavior)
  - Retrieval optimization (starting with lightweight keyword-based retrieval)
  - 15-question evaluation (`eval/`)
  - Token usage and cost comparison (`eval/`)
- **Part C (Selected Track) — Order Tracking Support Tool**:
  - Order search
  - Customer order history
  - Suggested replies
  - Delayed shipment flags
  - Multiple open ticket flags
- **Part A (Optional Stretch Goal)**:
  - Out of scope. **Do not implement Part A unless explicitly instructed by the user.**

## 2. Technology Stack

- **Language**: Python 3
- **Web Framework**: Flask
- **Frontend**: HTML, CSS, Vanilla JavaScript
- **Data Formats**: JSON (`kb/knowledge_base.json`), CSV (order and support ticket data under `part_c/data/`)
- **Testing**: `pytest`
- **Version Control**: Git

## 3. Architecture & Repository Layout

```text
daily-brew-assignment/
├── .env.example          # Placeholder environment configuration (no real secrets)
├── .gitignore            # Exclusions for venvs, caches, .env, generated outputs
├── AGENTS.md             # AI agent instructions and project conventions
├── AI_NOTES.md           # Log of actual AI mistakes and independent decisions
├── DECISIONS.md          # Architectural decisions and rationale
├── PROJECT_STATUS.md     # Current phase, completed/pending tasks, next approved step
├── README.md             # Project documentation and setup instructions
├── requirements.txt      # Minimal Python dependencies
├── ai-logs/              # AI collaboration logs (antigravity/, codex/)
├── eval/                 # 15-question evaluation harness, token/cost comparisons
├── kb/
│   └── knowledge_base.json  # Single JSON file storing all KB entries
├── part_b/               # Brew Buddy AI Customer Assistant (baseline + optimized)
├── part_c/               # Order Tracking Support Tool (Flask app)
│   ├── data/             # CSV order/ticket datasets
│   ├── static/
│   │   ├── css/          # Stylesheets
│   │   └── js/           # Vanilla JavaScript modules
│   └── templates/        # Jinja2/HTML templates
└── tests/                # pytest test suite
```

### Architectural Constraints

1. Store all knowledge-base entries in one file: `kb/knowledge_base.json`.
2. Preserve the original baseline implementation provided in the assignment; do not replace its underlying purpose.
3. Use lightweight keyword-based retrieval initially before considering heavier approaches.
4. Avoid unnecessary frameworks, ORMs, build tools, and dependencies.
5. Keep AI provider integration modular behind a clean provider abstraction.
6. Keep total API expenditure strictly below ₹200.
7. Never expose API keys, tokens, or secrets in code, docs, logs, or commits.

## 4. Coding Conventions

- Keep modules, functions, and templates small, readable, and single-purpose.
- Write clear docstrings for new Python modules, classes, and functions, and brief comments explaining *why* for non-obvious logic.
- Use Python standard library utilities where practical rather than adding third-party packages.
- Keep frontend code in `part_c/templates/`, `part_c/static/css/`, and `part_c/static/js/` using plain HTML, CSS, and Vanilla JavaScript (no frontend frameworks or bundlers).
- Separate data loading, business/retrieval logic, AI provider adapters, and Flask route handlers cleanly.
- Do not introduce unrequested features or premature abstractions.

## 5. Testing Instructions

- Automated tests live in `tests/` and run with `pytest`.
- Do not fabricate test results or report tests as passing unless you ran them after your final edit and observed all reported assertions pass.
- Do not claim application functionality works without running relevant verification (unit tests, route checks, or evaluation scripts).
- Note: During Phase 0 (setup/documentation), application code and tests are not yet implemented.

## 6. Security Requirements

- Never hardcode API keys, credentials, or secrets in source files, tests, fixtures, or documentation.
- Keep `.env` out of version control (`.gitignore` must ignore `.env` and `.env.*` while keeping `.env.example`).
- `.env.example` must contain only non-secret placeholder values.
- Sanitize or redact any sensitive values before writing logs or evaluation outputs.
- Track and respect the ₹200 maximum API spend ceiling across all development and evaluation runs.

## 7. AI Agent Instructions

### Shared Responsibilities (Antigravity & Codex)

- **Antigravity (Primary Implementation Agent):** Responsible for repository implementation, documentation updates, configuration, and running verification within the currently approved phase.
- **Codex (Independent Reviewer):** Responsible for independent code, documentation, and configuration review, identifying gaps or policy violations without altering approved phase scope.
- **Common Rules for Both Agents:**
  - Both must follow `AGENTS.md` and `PROJECT_STATUS.md`.
  - Both must preserve AI collaboration logs under `ai-logs/` (`ai-logs/antigravity/` and `ai-logs/codex/`).
  - Neither agent may independently advance project phases or begin unapproved phases without explicit user approval.

### Operational Rules

- **Work phase by phase**: Complete only the currently approved phase. Never implement multiple phases or jump ahead without explicit user approval.
- **Preserve existing files**: Do not overwrite existing files unnecessarily (including `kb/knowledge_base.json` or baseline files once added).
- **Document decisions**: Explain important architectural decisions in `DECISIONS.md` and ask the user before making major architectural changes.
- **Honest AI logging**: Record real mistakes and real independent decisions in `AI_NOTES.md` only when they actually occur. Never invent or pre-fill fabricated examples.
- **Maintain status**: Keep `PROJECT_STATUS.md` accurate at the end of each phase.
- **Git discipline**: Do not modify Git history, amend commits, commit changes, or push to remotes unless explicitly instructed by the user.
- **Scope discipline**: Do not implement Part A unless explicitly instructed.
