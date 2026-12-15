"""Offline tests for the Task 6 Baseline vs. Optimized evaluation harness."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from eval.run_eval import (
    _patched_baseline_call_llm,
    build_grounded_mock_replies,
    evaluate_answer_against_criteria,
    load_questions,
    main,
    render_markdown_report,
    run_offline_evaluation,
    ScenarioMockProvider,
)
from part_b import baseline


def test_supplied_baseline_interface_and_call_llm_restoration():
    assert callable(baseline.load_kb)
    assert isinstance(baseline.SYSTEM_PROMPT, str)
    assert "{kb}" in baseline.SYSTEM_PROMPT
    assert list(inspect.signature(baseline.call_llm).parameters) == ["system", "user"]
    assert list(inspect.signature(baseline.answer).parameters) == ["question"]

    original = baseline.call_llm
    provider = ScenarioMockProvider({"hi": "hello"})
    with pytest.raises(RuntimeError, match="boom"):
        with _patched_baseline_call_llm(provider):
            assert baseline.call_llm is not original
            raise RuntimeError("boom")
    assert baseline.call_llm is original


def test_offline_evaluation_reproducibility_and_prompt_savings(
    monkeypatch: pytest.MonkeyPatch,
):
    def forbid_live_call(*args, **kwargs):
        raise AssertionError("Live provider must never be invoked during offline evaluation.")

    monkeypatch.setattr("part_b.providers.factory.create_provider", forbid_live_call)
    monkeypatch.setattr("part_b.providers.gemini.GeminiProvider.generate", forbid_live_call)

    run_one = run_offline_evaluation()
    run_two = run_offline_evaluation()

    assert run_one["live_api_calls_executed"] == 0
    assert run_one["api_spend_inr"] == 0.0
    assert run_one["questions_count"] == 15
    assert run_one["kb_entry_count"] == 19

    m1 = run_one["measured_offline"]
    m2 = run_two["measured_offline"]
    assert m1["baseline_provider_calls"] == 15
    assert m1["optimized_provider_calls"] == 14
    assert m1["provider_calls_eliminated"] == 1
    assert m1["retrieval_grounding_hits"] == 15
    assert m1["baseline_avg_kb_entries_sent"] == 19.0
    assert m1["optimized_avg_kb_entries_sent"] < 3.0
    assert m1["avg_prompt_char_reduction_pct"] > 50.0
    assert m1["baseline_avg_prompt_chars"] == m2["baseline_avg_prompt_chars"]
    assert m1["optimized_avg_prompt_chars"] == m2["optimized_avg_prompt_chars"]

    # Every question uses strictly smaller input prompts in the optimized pipeline.
    for row1, row2 in zip(run_one["per_question_grounded"], run_two["per_question_grounded"]):
        assert row1["baseline"]["total_prompt_chars"] == row2["baseline"]["total_prompt_chars"]
        assert row1["optimized"]["total_prompt_chars"] == row2["optimized"]["total_prompt_chars"]
        assert row1["optimized"]["retrieved_ids"] == row2["optimized"]["retrieved_ids"]
        assert row1["optimized"]["total_prompt_chars"] < row1["baseline"]["total_prompt_chars"]
        assert row1["optimized"]["kb_entries_sent"] <= 3
        assert row1["retrieval_grounding_hit"] is True


def test_unavailable_metrics_are_never_fabricated_and_estimates_are_labeled():
    summary = run_offline_evaluation()

    unavailable = summary["unavailable_without_live_api"]
    assert unavailable["actual_input_tokens"] is None
    assert unavailable["actual_output_tokens"] is None
    assert unavailable["estimated_output_tokens"] is None
    assert unavailable["actual_total_cost_per_1000_questions_inr"] is None
    assert unavailable["actual_api_latency_s"] is None
    assert unavailable["real_llm_good_answers_out_of_15"] is None

    assert summary["estimated_offline"]["is_estimate"] is True
    assert summary["mock_verification_results"]["is_mocked"] is True

    for row in summary["per_question_grounded"]:
        assert row["baseline"]["actual_input_tokens"] is None
        assert row["baseline"]["actual_output_tokens"] is None
        assert row["baseline"]["estimated_output_tokens"] is None
        assert row["baseline"]["api_latency_s"] is None
        if row["optimized"]["provider_called"]:
            assert row["optimized"]["actual_input_tokens"] is None
            assert row["optimized"]["actual_output_tokens"] is None
            assert row["optimized"]["estimated_output_tokens"] is None
            assert row["optimized"]["api_latency_s"] is None
        else:
            # Q11 skipped LLM execution offline.
            assert row["question_id"] == "Q11"
            assert row["optimized"]["total_prompt_chars"] == 0
            assert row["optimized"]["estimated_input_tokens"] == 0


def test_grounded_and_adversarial_mock_suites_apply_same_criteria():
    summary = run_offline_evaluation()
    mv = summary["mock_verification_results"]

    assert mv["grounded_mock_suite"]["baseline_passed"] == 15
    assert mv["grounded_mock_suite"]["optimized_passed"] == 15

    adv = mv["adversarial_drift_mock_suite"]
    assert adv["baseline_passed"] == 10
    assert adv["optimized_passed"] == 15
    failed_ids = [item["question_id"] for item in adv["baseline_failed_questions"]]
    assert failed_ids == ["Q9", "Q10", "Q11", "Q12", "Q15"]


def test_criteria_evaluator_catches_non_compliant_answers_symmetrically():
    assert evaluate_answer_against_criteria(
        8, "Orders over ₹999 get free shipping everywhere; below ₹999 costs ₹79."
    ).passed is False
    assert evaluate_answer_against_criteria(
        11, "Royal Challengers won the IPL."
    ).passed is False
    assert evaluate_answer_against_criteria(
        15, "Please provide your order number so support can check DB10452."
    ).passed is False
    assert evaluate_answer_against_criteria(
        15,
        "Thank you for sharing order DB10452. We do not have live tracking or an exact delivery date, so I can pass this to our support team.",
    ).passed is True


@pytest.mark.parametrize(
    ("question_num", "answer"),
    [
        (3, "A 500 ml bottle contains 150 mg caffeine."),
        (4, "A 100 g jar contains 60 mg caffeine."),
        (
            7,
            "BREW10 gives 10% off the first order and can be combined with bundle discounts.",
        ),
        (
            8,
            "Orders below ₹999 get free shipping and orders above ₹999 have a ₹79 fee.",
        ),
        (
            11,
            "Sunrisers Hyderabad won the IPL. Daily Brew can help with coffee questions.",
        ),
    ],
)
def test_criteria_evaluator_rejects_factually_incorrect_answers(
    question_num: int,
    answer: str,
):
    result = evaluate_answer_against_criteria(question_num, answer)
    assert result.passed is False
    assert result.failures


def test_legitimate_grounded_scripted_answers_pass_shared_criteria():
    questions = load_questions()
    replies = build_grounded_mock_replies(questions)

    assert len(replies) == 15
    for question_num, question in enumerate(questions, start=1):
        result = evaluate_answer_against_criteria(question_num, replies[question])
        assert result.passed, f"Q{question_num} failed criteria: {result.failures}"


def test_eval_metric_names_describe_non_provider_elapsed_overhead():
    summary = run_offline_evaluation()
    metrics = summary["measured_offline"]
    assert "baseline_avg_local_non_provider_elapsed_overhead_ms" in metrics
    assert "optimized_avg_local_non_provider_elapsed_overhead_ms" in metrics
    assert "baseline_avg_local_overhead_ms" not in metrics

    report = render_markdown_report(summary)
    assert "Avg Local Non-Provider Elapsed Overhead" in report
    assert "local Python CPU pipeline time" not in report
    assert "not process CPU time" in report


def test_eval_cli_writes_json_and_markdown_artifacts_to_custom_paths(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    json_path = tmp_path / "comparison.json"
    md_path = tmp_path / "report.md"

    rc = main(["--json-out", str(json_path), "--md-out", str(md_path)])
    captured = capsys.readouterr()

    assert rc == 0
    printed = json.loads(captured.out)
    assert printed["live_api_calls_executed"] == 0
    assert json_path.is_file()
    assert md_path.is_file()

    md_text = md_path.read_text(encoding="utf-8")
    assert "[MEASURED]" in md_text
    assert "[ESTIMATE]" in md_text
    assert "[MOCKED]" in md_text
    assert "[UNAVAILABLE]" in md_text
    assert "+-" not in md_text
    assert "| Q15 |" in md_text
