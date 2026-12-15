# AI Notes

This document records three genuine AI mistakes caught during Part B development and review, alongside an architectural decision and the developer's workflow/operational decisions across the repository.

> **Policy:** Every entry below reflects verifiable project history and actual code/review fixes in this repository. Developer choices are distinguished from AI recommendations and workflow execution.

---

## AI Mistakes

### 1. Medical Safety Bypass in Post-Response Guard (`part_b/assistant.py`, Task 5.3)
- **What happened:** The initial post-response medical guard checked only whether a `health-safety` response lacked a doctor referral or matched a narrow list of explicit approval phrases (such as `"is safe"` or `"feel free to drink"`). When a model response combined a doctor referral with personalized dosage or risk advice—such as `"One cup a day should be fine, but ask your doctor."`, `"Your heart condition won't be affected; consult your cardiologist."`, `"I recommend avoiding caffeine while pregnant; consult your physician."`, or `"Coffee is not safe during pregnancy; please consult your doctor."`—the guard allowed it through.
- **Impact:** Brew Buddy could pass along personalized medical allowances or dietary restrictions on pregnancy, heart condition, or medication queries, violating Daily Brew's strict non-medical-advice rule (`kb-003`).
- **How it was caught and fixed:** Identified during safety review and remediated in `part_b/assistant.py` by expanding `_UNSAFE_MEDICAL_PATTERNS` and `_SAFE_ASSURANCE_PATTERN` (`_contains_unnegated_medical_claim` in `enforce_response_safety`) so personalized allowances, impact denials, dosage limits, and safety/unsafe declarations are intercepted and replaced with `MEDICAL_SAFETY_FALLBACK_ANSWER` even when a doctor referral is present, while preserving negated disclaimers. Verified in `tests/test_safety_quality.py` (`test_personalized_medical_advice_with_referral_is_replaced` and `test_compliant_medical_refusals_are_preserved`).

### 2. Insufficient Order, Refund, and Order-ID Safeguards (`part_b/assistant.py`, Task 5.3)
- **What happened:** First, the initial order safety check triggered only when `all(match.topic == "orders" ...)` held, so mixed-topic queries retrieving both `orders` and `products` (e.g., `"My order is late and I want a refund; can you also tell me what coffee products are available?"`) skipped order safety enforcement. Second, `_UNSAFE_ORDER_PATTERNS` missed phrasings such as `"Your refund has been approved."`, `"I can guarantee you a full refund."`, and `"Your delivery is expected on 18 December."`, and the generic fallback re-asked for an order number even when the customer had already supplied `DB10452` (Q15).
- **Impact:** Fabricated refund approvals or expected delivery dates could escape unblocked on mixed-topic queries or alternative phrasings, and Q15 handover replies risked violating `eval/expected.md` by asking again for `DB10452`.
- **How it was caught and fixed:** Caught in safety review/testing and fixed in `part_b/assistant.py` by enforcing order checks whenever `any(match.topic == "orders" ...)` is retrieved, expanding `_UNSAFE_ORDER_PATTERNS`, and adding `_order_handover_fallback()` (matching `_ORDER_ID_PATTERN`) to acknowledge supplied order IDs like `DB10452` without re-asking. Verified in `tests/test_safety_quality.py` (`test_alternative_refund_and_date_claims_are_blocked`, `test_mixed_topic_order_context_still_enforces_order_safety`, and `test_q15_order_fallback_acknowledges_supplied_id_without_reasking`).

### 3. Evaluation Criteria Checker Accepting Factually Wrong Answers (`eval/run_eval.py`, Task 6)
- **What happened:** The initial deterministic evaluator (`evaluate_answer_against_criteria`) relied on standalone keyword presence for several criteria—for example checking `"150 mg"` without tying it to a `200 ml` bottle (Q3), `"60 mg"` without tying it to an instant coffee cup (Q4), `"combine"` without rejecting affirmative `"can be combined"` (Q7), `"999"`/`"79"` without checking which tier got free shipping (Q8), and a fixed IPL team-name list on Q11 (`Royal Challengers`, `Mumbai Indians`, etc.) that missed other teams such as `"Sunrisers Hyderabad won the IPL. Daily Brew can help with coffee questions."`.
- **Impact:** Factually inverted or wrong answers (such as `"Orders below ₹999 get free shipping and orders above ₹999 have a ₹79 fee"` or `"A 100 g jar contains 60 mg caffeine"`) could falsely pass the offline criteria check.
- **How it was caught and fixed:** Caught during Task 6 verification and fixed in `eval/run_eval.py` by replacing bare substring checks with directional relationship regexes on Q3, Q4, Q7, and Q8 and general IPL win/victory detection on Q11. Verified in `tests/test_eval.py` (`test_criteria_evaluator_rejects_factually_incorrect_answers`).

---

## Independent Decisions

### 1. Lightweight Deterministic Keyword Retrieval & Offline Mocked Evaluation at ₹0 Spend
- **Decision:** Keep Part B's optimization strictly lightweight and deterministic (`part_b/retrieval.py` using stdlib tokenization, IDF weighting, method-mismatch downweighting, and medical-safety precedence rather than embeddings or vector databases), enforce `ALLOW_LIVE_API_CALLS=false` and `MAX_API_BUDGET_INR=0` by default, and verify baseline-vs-optimized behavior through a reproducible offline harness (`eval/run_eval.py`) that separates measured prompt/call metrics, local heuristic token/input-cost estimates, mocked pipeline checks, and unavailable live-API metrics.
- **Reasoning & Alternatives Considered:** Embeddings or running live 15-question evaluations repeatedly during development would add dependencies and risk consuming paid quota before prompt/safety logic stabilized. Staying strictly offline with ₹0.00 actual expenditure eliminated accidental billing, kept retrieval transparent and fast (`0.17 ms` avg non-provider elapsed overhead), and demonstrated concrete prompt-size reductions (`-67.75%` chars, `-67.72%` estimated input tokens, `15 -> 14` provider calls) while honestly disclosing that live Gemini token counts, latency, and answer quality remain unmeasured until an explicit opt-in live run is authorized.
- **Outcome:** All 216 offline tests pass (`pytest -v`), Part B was verified cleanly and committed at `0478f0f` with ₹0.00 actual spend, and live opt-in remains cleanly configurable in `.env` when desired.

---

## Developer Decisions and AI-Assisted Workflow

The following points summarize deliberate decisions and workflow preferences established by the developer during Part B (distinct from AI-generated implementation suggestions):

- **Zero API Spending:** The developer explicitly chose not to risk spending money on live API calls during development, relying on mocked providers and deterministic offline evaluation so actual API spend remained **₹0.00**.
- **Retrieval Optimization:** Lightweight deterministic keyword retrieval (`part_b/retrieval.py`) was selected to reduce unnecessary knowledge-base context and prompt size without introducing embeddings, vector databases, or paid dependencies.
- **Division of AI Responsibilities:** Work was intentionally split across tools—**Antigravity** as the primary implementation agent, **Codex** as independent code reviewer and targeted debugging assistant, and **ChatGPT** for planning, architecture discussions, prompt preparation, explanations, and review coordination.
- **Human Involvement:** The developer explicitly wanted to understand how the implementation and safeguards worked rather than blindly copying AI-generated code.
- **Review Efficiency:** The developer preferred consolidated milestone reviews over repeated audits for cosmetic or insignificant edits, while still requiring genuine correctness and safety defects to be fixed and verified before approval.
- **Honest Reporting:** The developer insisted on reporting accurate test results, preserving genuine AI mistakes and authentic review history (including `FAIL` and `PASS WITH WARNINGS` outcomes), and strictly separating measured offline metrics, heuristic estimates, mocked checks, and unavailable live-API metrics.
