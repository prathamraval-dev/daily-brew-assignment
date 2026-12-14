# Decisions

This file records the core architectural and scope decisions for the Daily Brew assignment, along with their reasoning.

---

## Assignment Scope Decisions

### Scope 1: Part B (Mandatory) + Part C (Order Tracking Support Tool), Part A Excluded
- **Decision:** Implement Part B (Brew Buddy AI Customer Assistant) as mandatory and Part C (Order Tracking Support Tool) as our selected choice. Treat Part A as an optional future stretch goal and do not implement it unless explicitly instructed.
- **Reasoning:** Keeps development focused on delivering reliable, well-tested implementations for the two required/selected parts within time and budget constraints without scope creep.
- **Status:** Approved

---

## Architectural Decisions

### ADR-001: Single `knowledge_base.json` File for All Knowledge-Base Entries
- **Decision:** Store all Brew Buddy knowledge-base entries in one file at `kb/knowledge_base.json`.
- **Reasoning:** Centralizing entries in a single JSON file simplifies loading, inspection, version control diffs, schema validation, and retrieval benchmarking without introducing database setup or multi-file synchronization complexity.
- **Status:** Approved

### ADR-002: Preserve the Original Baseline Implementation
- **Decision:** Keep the original baseline implementation provided in the assignment intact and preserve its underlying purpose rather than overwriting or replacing it.
- **Reasoning:** An authentic, unmodified baseline is required for fair before-and-after evaluation of retrieval accuracy, response quality, token usage, and API cost.
- **Status:** Approved

### ADR-003: Use Lightweight Keyword-Based Retrieval Initially
- **Decision:** Implement retrieval optimization starting with lightweight keyword-based retrieval (e.g., tokenization, normalization, keyword/field weighting) rather than embeddings or vector databases.
- **Reasoning:** Keyword-based retrieval requires zero external dependencies, incurs zero embedding API cost, executes deterministically and fast in memory for a small D2C knowledge base, and establishes a clear interpretable baseline before evaluating whether heavier methods are ever needed.
- **Status:** Approved

### ADR-004: Avoid Unnecessary Frameworks and Dependencies
- **Decision:** Restrict the stack to Python, Flask, HTML, CSS, Vanilla JavaScript, JSON, CSV, and `pytest`, avoiding extra frontend frameworks, ORMs, build pipelines, or heavy AI orchestration libraries.
- **Reasoning:** Minimizing dependencies reduces setup friction, lowers security and compatibility surface area, keeps the codebase transparent to review, and fits the scale of a take-home assignment.
- **Status:** Approved

### ADR-005: Keep AI Provider Integration Modular
- **Decision:** Isolate AI model/provider calls behind a modular interface/adapter in `part_b/` rather than coupling business logic or evaluation scripts to a specific vendor SDK.
- **Reasoning:** A modular boundary makes it straightforward to swap providers or mock responses during `pytest` unit tests, track token usage consistently in one place, and avoid vendor lock-in.
- **Status:** Approved

### ADR-006: Keep Total API Expenditure Strictly Below ₹200
- **Decision:** Enforce a hard API spend ceiling strictly below ₹200 (`< ₹200`) across all development, testing, and 15-question evaluation runs. The application must reject any request if its projected spending would reach or exceed ₹200 (`>= ₹200`).
- **Reasoning:** Controls cost on a take-home assignment, enforces a strict pre-flight budget guard rather than a soft warning, encourages concise prompts and compact retrieved context (directly aligning with token optimization goals), and prevents accidental runaway API calls during testing (tests should mock API calls by default).
- **Status:** Approved

### ADR-007: Never Expose API Keys or Secrets
- **Decision:** Store all secrets exclusively in untracked local `.env` files (ignored via `.gitignore`), provide only non-secret placeholders in `.env.example`, and never hardcode keys or print secrets in logs or responses.
- **Reasoning:** Prevents accidental credential leakage in Git history, AI logs, or evaluation artifacts, following basic application security hygiene.
- **Status:** Approved
