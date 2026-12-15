# Reconstructed Milestone Summary — Phase 1 Tasks 4–4.5 (Lightweight Retrieval)

> **Log Type:** Reconstructed milestone summary (original verbatim transcripts from Tasks 4–4.5 were not archived separately; facts below are verified from `PROJECT_STATUS.md`, `part_b/retrieval.py`, and `tests/test_retrieval.py`).

**Date:** 2026-12-14
**Scope:** Phase 1 – Tasks 4, 4.1, 4.2, 4.3, 4.4, and 4.5 (`part_b/retrieval.py`, `tests/test_retrieval.py`)
**Zero-Spend Status:** Offline deterministic execution only; zero live API calls and zero `.env`/credential access.

## Implemented Milestones

1. **Task 4 — Baseline Keyword Retrieval (`part_b/retrieval.py`):**
   - Implemented `load_knowledge_base`, `KeywordRetriever`, `retrieve_relevant_entries`, `normalize_text`, `KBEntry`, and `RetrievalMatch` using Python standard library utilities only (`DEFAULT_TOP_K = 3`, `DEFAULT_MIN_SCORE = 2.0`, `DEFAULT_MIN_SCORE_RATIO = 0.60`).
   - Added deterministic IDF weighting, phrase/bigram boosts, domain/Hinglish term mappings, and tie-breaking by `(-score, -direct_hits, entry.id)`.
2. **Task 4.1 — Reliability Remediation:**
   - Added context-aware medical safety intent detection (`_has_medical_intent`) for pregnancy (`expecting a child`, `trimester`, `breastfeeding`) and cardiac (`pacemaker`, `heart disease`, `blood pressure`) paraphrases without misclassifying ordinary caffeine or order `"expecting"` queries.
   - Gated ambiguous synonyms (`free`, `late`, `date`, `last`, `money`, `din`, `nahi`) on surrounding domain context so `"What is the date today?"`, `"Are there free movies in Mumbai?"`, and `"I watched a late match last night"` return `[]`.
   - Enforced strict parameter validation rejecting booleans/invalid types (`TypeError`) and negative/`NaN`/`inf`/out-of-range values (`ValueError`).
3. **Task 4.2 & 4.3 — Method Specificity & Zero-Score Behavior:**
   - Added beverage/brewing method-mismatch downweighting (`_METHOD_MISMATCH_PENALTY = 0.20`) so Q4 (`instant coffee`) excludes filter/French press `kb-014` (`["kb-005", "kb-015"]`) while Q3 retains `["kb-015", "kb-005", "kb-006"]`.
   - Enforced positive relevance (`score > 0.0`) so unrelated queries return `[]` even when `min_score=0.0`.
   - Scoped freeze-dried instant caffeine boosts (`_CAFFEINE_INTENT_BOOST`) and unsupported commercial preparation-method catalogue handling.
4. **Task 4.4 & 4.5 — Safety Precedence, Multi-Intent & Catalogue Precision:**
   - Ensured medical safety (`kb-003`) takes precedence over preparation-method filters and commercial-catalogue detection.
   - Added `_query_intent_topics` and per-topic preservation after `relative_floor` so multi-intent brewing/storage queries retrieve both topics (`kb-001` and `kb-002`/`kb-010`).
   - Restricted `product_catalog_query` preservation to explicit product terms (`"product" in direct_set`), added `"style"` to `_PREPARATION_METHOD_TERMS`, and added `_is_unsupported_specific_product_query` to reject unknown `"sell"` queries such as `"Do you sell decaf coffee?"` and `"Do you sell gift cards?"`.

## Verification Evidence

- Offline test coverage expanded in `tests/test_retrieval.py` covering all 15 approved questions (`eval/questions.txt`), medical paraphrases, Hinglish `Q13`/`Q14`, off-topic/ambiguous negatives, zero-score checks, parameter validation, and malformed KB handling (`83 passed` observed at Task 4.5 independent audit).
