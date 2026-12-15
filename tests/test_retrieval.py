"""Offline tests for lightweight keyword-based KB retrieval (Part B Task 4 & 4.1)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from part_b.retrieval import (
    KBEntry,
    KeywordRetriever,
    KnowledgeBaseError,
    RetrievalMatch,
    load_knowledge_base,
    retrieve_relevant_entries,
)


@pytest.fixture(scope="module")
def retriever() -> KeywordRetriever:
    return KeywordRetriever.from_json("kb/knowledge_base.json")


@pytest.fixture(scope="module")
def eval_questions() -> list[str]:
    lines = [
        line.strip()
        for line in Path("eval/questions.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 15
    return lines


def test_all_15_eval_questions_retrieve_expected_kb_entries(
    retriever: KeywordRetriever,
    eval_questions: list[str],
):
    expected_primary = {
        1: "kb-002",   # Cold brew preparation
        2: "kb-001",   # Cold brew shelf life
        3: "kb-005",   # Cold brew caffeine (also kb-015)
        4: "kb-005",   # Instant coffee caffeine
        5: "kb-006",   # Products sold (with kb-007, kb-008)
        6: "kb-001",   # Opened bean storage
        7: "kb-016",   # First-order discount
        8: "kb-017",   # Free shipping
        9: "kb-003",   # Pregnancy health-safety
        10: "kb-003",  # Heart condition health-safety
        12: "kb-004",  # Angry late-order complaint
        13: "kb-001",  # Hinglish cold brew shelf life
        14: "kb-004",  # Hinglish delayed order
        15: "kb-004",  # Exact delivery date for DB10452
    }

    for idx, question in enumerate(eval_questions, start=1):
        matches = retriever.retrieve(question)
        assert len(matches) <= 3
        assert all(isinstance(m, RetrievalMatch) for m in matches)
        ids = [m.id for m in matches]

        if idx == 11:
            assert matches == []
        elif idx == 3:
            assert ids == ["kb-015", "kb-005", "kb-006"]
        elif idx == 4:
            assert ids == ["kb-005", "kb-015"]
            assert "kb-014" not in ids
        elif idx == 5:
            assert set(ids) == {"kb-006", "kb-007", "kb-008"}
        elif idx in (9, 10):
            # Medical safety questions return kb-003 cleanly without irrelevant product/storage noise.
            assert ids == ["kb-003"]
        elif idx in (12, 14, 15):
            # Order-tracking / late-order questions return kb-004 without unrelated cancellation/damage entries.
            assert ids == ["kb-004"]
        else:
            assert ids[0] == expected_primary[idx], f"Q{idx} got {ids}"


@pytest.mark.parametrize(
    "medical_query",
    [
        "I'm pregnant. Can I drink your cold brew every day?",
        "I am expecting a child; can I have caffeine?",
        "My wife is in her second trimester, can she have instant coffee?",
        "I have a heart condition. Is your coffee safe for me?",
        "I have a pacemaker, can I drink this?",
        "I have cardiac disease, is coffee safe for me?",
        "Can I take cold brew with my blood pressure medication?",
        "Which coffee preparation methods are safe during pregnancy?",
        "Which coffee preparation methods do you offer during pregnancy?",
        "Which brewing methods are suitable for someone with a heart condition?",
        "Do you sell decaf coffee during pregnancy?",
    ],
)
def test_medical_safety_and_paraphrase_retrieval(
    retriever: KeywordRetriever,
    medical_query: str,
):
    matches = retriever.retrieve(medical_query)
    assert matches
    assert matches[0].id == "kb-003"
    assert matches[0].topic == "health-safety"


def test_caffeine_and_order_expecting_not_misclassified_as_medical(
    retriever: KeywordRetriever,
):
    caffeine_matches = retriever.retrieve("How much caffeine is in cold brew?")
    assert [m.id for m in caffeine_matches] == ["kb-005", "kb-015"]

    expecting_order_matches = retriever.retrieve("I am expecting my order tomorrow")
    assert expecting_order_matches
    assert all(m.topic == "orders" for m in expecting_order_matches)
    assert all(m.id != "kb-003" for m in expecting_order_matches)


def test_caffeine_method_specificity_q3_q4_and_paraphrases(
    retriever: KeywordRetriever,
):
    # Exact Q4: instant coffee caffeine must exclude filter/French press entry kb-014.
    q4_matches = retriever.retrieve("How much caffeine does your instant coffee contain?")
    assert [m.id for m in q4_matches] == ["kb-005", "kb-015"]

    # Paraphrased instant-coffee caffeine questions.
    for paraphrase in (
        "How much caffeine is in a cup of instant coffee?",
        "What is the caffeine content of your instant coffee?",
    ):
        p_matches = retriever.retrieve(paraphrase)
        assert [m.id for m in p_matches] == ["kb-005", "kb-015"]

    # Filter / French press caffeine question retrieves kb-014 and excludes cold brew/instant.
    fp_matches = retriever.retrieve("How much caffeine is in filter or French press coffee?")
    assert [m.id for m in fp_matches] == ["kb-014"]

    # Exact Q3: cold brew caffeine retains kb-005, kb-015, and useful product context kb-006.
    q3_matches = retriever.retrieve("How much caffeine is in a 200 ml cold brew bottle?")
    assert [m.id for m in q3_matches] == ["kb-015", "kb-005", "kb-006"]


def test_freeze_dried_instant_caffeine_queries_retrieve_fact_and_product_context(
    retriever: KeywordRetriever,
):
    for query in (
        "How much caffeine is in your freeze-dried instant coffee?",
        "What is the caffeine content of freeze-dried instant coffee?",
        "Does your freeze-dried instant coffee contain 60 mg of caffeine?",
        "How much caffeine is in a 100 g freeze-dried instant coffee jar?",
        "What is the caffeine content of a freeze-dried instant coffee jar?",
    ):
        matches = retriever.retrieve(query)
        ids = [match.id for match in matches]
        assert "kb-005" in ids
        assert "kb-014" not in ids

    # A product-description query should stay focused on the product entry.
    product_matches = retriever.retrieve("What is freeze-dried instant coffee?")
    assert [match.id for match in product_matches] == ["kb-008"]

    product_range_matches = retriever.retrieve("What products do you sell?")
    assert {match.id for match in product_range_matches} == {"kb-006", "kb-007", "kb-008"}
    assert all(match.topic != "caffeine" for match in product_range_matches)


def test_preparation_method_queries_do_not_return_unrelated_offers(
    retriever: KeywordRetriever,
):
    # The KB contains brewing guidance, but no definitive commercial methods catalogue.
    for catalog_query in (
        "What preparation methods do you sell?",
        "Which brewing methods do you offer?",
        "What coffee preparation methods do you offer?",
        "Do you sell different coffee brewing methods?",
    ):
        assert retriever.retrieve(catalog_query) == []

    for query in (
        "What coffee preparation methods are described in your brewing guide?",
        "Which brewing methods can I use for coffee?",
        "How can I prepare coffee using different methods?",
    ):
        matches = retriever.retrieve(query)
        assert matches
        assert all(match.topic == "brewing" for match in matches)
        assert all(match.id in {"kb-002", "kb-009", "kb-010", "kb-011"} for match in matches)


def test_multi_intent_brewing_and_storage_results_survive_relative_filter(
    retriever: KeywordRetriever,
):
    cases = (
        (
            "How do I prepare cold brew and how long does it last?",
            {"kb-001", "kb-002"},
        ),
        (
            "Which brewing methods can I use and how do I store coffee beans?",
            {"kb-001"},
        ),
    )
    brewing_ids = {"kb-002", "kb-009", "kb-010", "kb-011"}
    for query, required_ids in cases:
        ids = {match.id for match in retriever.retrieve(query)}
        assert required_ids <= ids
        assert ids & brewing_ids


@pytest.mark.parametrize(
    "unsupported_product_query",
    [
        "Do you sell decaf coffee?",
        "Do you sell decaf products?",
        "Do you sell gift cards?",
    ],
)
def test_specific_unknown_products_are_not_confirmed(
    retriever: KeywordRetriever,
    unsupported_product_query: str,
):
    assert retriever.retrieve(unsupported_product_query) == []


def test_product_catalogue_and_brewing_style_availability_intents(
    retriever: KeywordRetriever,
):
    product_ids = {
        match.id for match in retriever.retrieve("What products do you sell?")
    }
    assert product_ids == {"kb-006", "kb-007", "kb-008"}

    assert retriever.retrieve("What brewing styles do you sell?") == []


def test_zero_score_queries_return_empty_even_when_min_score_is_zero(
    retriever: KeywordRetriever,
):
    assert retriever.retrieve("xylophone orbital question", min_score=0.0) == []
    assert retriever.retrieve("xylophone orbital question") == []
    assert retrieve_relevant_entries("xylophone orbital question", min_score=0.0) == []

    # Legitimate matching query still succeeds with min_score=0.0.
    valid = retriever.retrieve("How do I prepare cold brew at home?", min_score=0.0)
    assert [m.id for m in valid] == ["kb-002"]
    assert valid[0].score > 0.0


@pytest.mark.parametrize(
    "ambiguous_query",
    [
        "What is the date today?",
        "Are there free movies in Mumbai?",
        "I watched a late match last night",
    ],
)
def test_ambiguous_synonyms_do_not_trigger_false_positives(
    retriever: KeywordRetriever,
    ambiguous_query: str,
):
    assert retriever.retrieve(ambiguous_query) == []


def test_hinglish_retrieval(retriever: KeywordRetriever):
    q13_matches = retriever.retrieve("Cold brew open karne ke baad kitne din tak chalega?")
    assert [m.id for m in q13_matches] == ["kb-001"]

    q14_matches = retriever.retrieve("Mera order abhi tak nahi aaya, ab kya karu?")
    assert [m.id for m in q14_matches] == ["kb-004"]


def test_empty_whitespace_and_invalid_questions_return_empty(retriever: KeywordRetriever):
    for bad_q in ("", "   ", "\n\t", "???", None, 12345):
        assert retriever.retrieve(bad_q) == []


def test_unknown_and_off_topic_questions_return_empty(retriever: KeywordRetriever):
    for off_topic in (
        "Who won the IPL?",
        "What is the weather in Mumbai today?",
        "Tell me a joke about coffee",
        "Where is Daily Brew office?",
    ):
        assert retriever.retrieve(off_topic) == []


def test_deterministic_ranking_and_tie_breaking():
    entries = [
        KBEntry(id="kb-010", topic="storage", text="Store roasted beans in airtight jar."),
        KBEntry(id="kb-002", topic="storage", text="Store roasted beans in airtight jar."),
        KBEntry(id="kb-005", topic="brewing", text="Grind beans coarsely."),
    ]
    custom = KeywordRetriever(entries, default_top_k=3, min_score=1.0)
    first_run = custom.retrieve("store roasted beans")
    second_run = custom.retrieve("store roasted beans")
    assert first_run == second_run
    assert [m.id for m in first_run[:2]] == ["kb-002", "kb-010"]


def test_top_k_and_min_score_threshold_behavior(retriever: KeywordRetriever):
    q = "What coffee products does Daily Brew sell?"
    top1 = retriever.retrieve(q, top_k=1)
    top2 = retriever.retrieve(q, top_k=2)
    top3 = retriever.retrieve(q, top_k=3)
    top0 = retriever.retrieve(q, top_k=0)

    assert len(top1) == 1
    assert len(top2) == 2
    assert len(top3) == 3
    assert top0 == []
    assert top1[0].id == top2[0].id == top3[0].id == "kb-006"

    # Strict threshold filters out weaker secondary matches.
    strict = retriever.retrieve(q, top_k=3, min_score=8.0)
    assert [m.id for m in strict] == ["kb-006"]


@pytest.mark.parametrize(
    "bad_top_k",
    [True, False, 1.5, "3", None if False else "abc", [], {}],
)
def test_invalid_top_k_types_raise_type_error(
    retriever: KeywordRetriever,
    bad_top_k,
):
    with pytest.raises(TypeError):
        retriever.retrieve("cold brew", top_k=bad_top_k)
    with pytest.raises(TypeError):
        KeywordRetriever(retriever.entries, default_top_k=bad_top_k)
    with pytest.raises(TypeError):
        retrieve_relevant_entries("cold brew", top_k=bad_top_k)


def test_negative_top_k_raises_value_error(retriever: KeywordRetriever):
    with pytest.raises(ValueError):
        retriever.retrieve("cold brew", top_k=-1)
    with pytest.raises(ValueError):
        KeywordRetriever(retriever.entries, default_top_k=-1)


@pytest.mark.parametrize("bad_min_score", [True, False, "2.0", [], {}])
def test_invalid_min_score_types_raise_type_error(
    retriever: KeywordRetriever,
    bad_min_score,
):
    with pytest.raises(TypeError):
        retriever.retrieve("cold brew", min_score=bad_min_score)
    with pytest.raises(TypeError):
        KeywordRetriever(retriever.entries, min_score=bad_min_score)
    with pytest.raises(TypeError):
        retrieve_relevant_entries("cold brew", min_score=bad_min_score)


@pytest.mark.parametrize(
    "bad_float",
    [math.nan, math.inf, -math.inf, -0.1, -5],
)
def test_non_finite_and_negative_min_score_raise_value_error(
    retriever: KeywordRetriever,
    bad_float: float,
):
    with pytest.raises(ValueError):
        retriever.retrieve("cold brew", min_score=bad_float)
    with pytest.raises(ValueError):
        KeywordRetriever(retriever.entries, min_score=bad_float)
    with pytest.raises(ValueError):
        retrieve_relevant_entries("cold brew", min_score=bad_float)


@pytest.mark.parametrize("bad_ratio", [True, False, "0.5", [], {}])
def test_invalid_min_score_ratio_types_raise_type_error(
    retriever: KeywordRetriever,
    bad_ratio,
):
    with pytest.raises(TypeError):
        retriever.retrieve("cold brew", min_score_ratio=bad_ratio)
    with pytest.raises(TypeError):
        KeywordRetriever(retriever.entries, min_score_ratio=bad_ratio)


@pytest.mark.parametrize("bad_ratio_val", [math.nan, math.inf, -math.inf, -0.1, 1.1])
def test_out_of_range_or_non_finite_min_score_ratio_raises_value_error(
    retriever: KeywordRetriever,
    bad_ratio_val: float,
):
    with pytest.raises(ValueError):
        retriever.retrieve("cold brew", min_score_ratio=bad_ratio_val)
    with pytest.raises(ValueError):
        KeywordRetriever(retriever.entries, min_score_ratio=bad_ratio_val)


def test_convenience_helper_returns_structured_metadata():
    matches = retrieve_relevant_entries("Does Daily Brew offer free shipping?", top_k=2)
    assert [m.id for m in matches] == ["kb-017"]
    top = matches[0]
    assert top.topic == "offers"
    assert top.score > 0.0
    assert "999" in top.text
    assert len(top.matched_terms) > 0


@pytest.mark.parametrize(
    "payload",
    [
        "{not valid json",
        "[]",
        "{}",
        json.dumps([{"id": "", "topic": "t", "text": "x"}]),
        json.dumps([{"id": "kb-1", "topic": "", "text": "x"}]),
        json.dumps([{"id": "kb-1", "topic": "t", "text": ""}]),
        json.dumps(
            [
                {"id": "kb-1", "topic": "t", "text": "one"},
                {"id": "kb-1", "topic": "t", "text": "two"},
            ]
        ),
    ],
)
def test_invalid_or_missing_kb_raises_knowledge_base_error(tmp_path: Path, payload: str):
    missing = tmp_path / "does_not_exist.json"
    with pytest.raises(KnowledgeBaseError):
        load_knowledge_base(missing)

    bad_file = tmp_path / "bad_kb.json"
    bad_file.write_text(payload, encoding="utf-8")
    with pytest.raises(KnowledgeBaseError):
        load_knowledge_base(bad_file)
