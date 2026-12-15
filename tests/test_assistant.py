"""Offline unit tests for Brew Buddy assistant architecture (Task 5.1)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from part_b.assistant import (
    MAX_RETRIEVED_ENTRIES,
    NO_MATCH_FALLBACK_ANSWER,
    AssistantResponse,
    BrewBuddyAssistant,
    InvalidResponseError,
    answer_question,
    build_prompt,
    format_kb_context,
    validate_question,
    validate_response,
)
from part_b.providers.base import (
    AuthenticationError,
    BudgetExceededError,
    LiveCallsDisabledError,
    LLMProvider,
    LLMResult,
    ProviderNetworkError,
    QuotaExhaustedError,
    RateLimitError,
)
from part_b.providers.config import PricingRatesINR, QuotaLimits
from part_b.providers.gemini import GeminiProvider
from part_b.providers.quota import QuotaTracker
from part_b.retrieval import KeywordRetriever, RetrievalMatch


_UNSET = object()


class RecordingMockProvider(LLMProvider):
    """Offline mock provider that records calls and returns a canned LLMResult."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        model: str = "gemini-3.5-flash-lite",
        response: object = _UNSET,
        error: Exception | None = None,
    ) -> None:
        super().__init__(model=model)
        self.calls: list[tuple[str, str]] = []
        self._response = (
            LLMResult(
                provider="gemini",
                model=model,
                text="Steep coarse-ground coffee in cold water at a 1:8 ratio for 12-16 hours, then strain.",
                input_tokens=140,
                output_tokens=24,
                latency_s=0.18,
            )
            if response is _UNSET
            else response
        )
        self._error = error

    def generate(self, system: str, user: str) -> LLMResult:
        self.calls.append((system, user))
        if self._error is not None:
            raise self._error
        return self._response  # type: ignore[return-value]


class SpyRetriever:
    """Wraps KeywordRetriever to record invocations and returned match counts."""

    def __init__(self, inner: KeywordRetriever) -> None:
        self.inner = inner
        self.calls: list[tuple[str | None, int | None]] = []

    def retrieve(self, question: str | None, *, top_k: int | None = None):
        self.calls.append((question, top_k))
        return self.inner.retrieve(question, top_k=top_k)


@pytest.fixture
def real_retriever() -> KeywordRetriever:
    return KeywordRetriever.from_json()


def test_assistant_invokes_retrieval_caps_to_three_and_calls_provider(
    real_retriever: KeywordRetriever,
):
    spy = SpyRetriever(real_retriever)
    provider = RecordingMockProvider()
    assistant = BrewBuddyAssistant(retriever=spy, provider=provider, top_k=3)

    res = assistant.answer("  What coffee products does Daily Brew sell?  ")

    assert isinstance(res, AssistantResponse)
    assert spy.calls == [("What coffee products does Daily Brew sell?", 3)]
    assert 1 <= len(res.retrieved_entries) <= MAX_RETRIEVED_ENTRIES
    assert res.retrieved_ids == ("kb-006", "kb-007", "kb-008")
    assert res.provider_called is True
    assert res.used_fallback is False
    assert res.provider == "gemini"
    assert res.model == "gemini-3.5-flash-lite"
    assert res.input_tokens == 140
    assert res.output_tokens == 24
    assert res.latency_s == 0.18

    assert len(provider.calls) == 1
    sent_system, sent_user = provider.calls[0]
    assert sent_user == "What coffee products does Daily Brew sell?"
    for entry in res.retrieved_entries:
        assert entry.id in sent_system
        assert entry.text in sent_system


def test_retriever_with_higher_default_top_k_never_exceeds_three(
    real_retriever: KeywordRetriever,
):
    wide_retriever = KeywordRetriever(real_retriever.entries, default_top_k=10)
    provider = RecordingMockProvider()
    assistant = BrewBuddyAssistant(retriever=wide_retriever, provider=provider)

    res = assistant.answer("What coffee products does Daily Brew sell?")
    assert len(res.retrieved_entries) <= MAX_RETRIEVED_ENTRIES


def test_build_prompt_contains_all_required_grounding_instructions():
    match = RetrievalMatch(
        id="kb-003",
        topic="health-safety",
        text="Consult a doctor for pregnancy or heart concerns.",
        score=20.0,
        matched_terms=("pregnancy",),
    )
    prompt = build_prompt("I'm pregnant. Can I drink your cold brew?", [match])

    lowered = prompt.system.lower()
    assert "only using the supplied daily brew knowledge base" in lowered
    assert "never invent product details, prices, offers, policies" in lowered
    assert "unavailable" in lowered
    assert "never give medical advice" in lowered
    assert "doctor or qualified healthcare professional" in lowered
    assert "frustrated or angry customers politely" in lowered
    assert "unrelated general-knowledge questions" in lowered
    assert "[kb-003 | topic=health-safety]" in prompt.system
    assert match.text in prompt.system
    assert prompt.user == "I'm pregnant. Can I drink your cold brew?"


def test_build_prompt_rejects_more_than_three_entries_and_formats_empty():
    dummy_matches = [
        RetrievalMatch(
            id=f"kb-00{i}",
            topic="products",
            text=f"Item {i}",
            score=5.0,
            matched_terms=("item",),
        )
        for i in range(1, 5)
    ]
    with pytest.raises(ValueError):
        build_prompt("What products do you sell?", dummy_matches)

    assert format_kb_context([]) == "[NO RELEVANT KNOWLEDGE BASE ENTRIES FOUND]"
    empty_prompt = build_prompt("Who won the IPL?", [])
    assert "[NO RELEVANT KNOWLEDGE BASE ENTRIES FOUND]" in empty_prompt.system


@pytest.mark.parametrize(
    "no_match_query",
    [
        "Who won the IPL?",
        "Do you sell gift cards?",
        "What is the date today?",
        "???",
    ],
)
def test_no_match_queries_return_grounded_fallback_without_calling_provider(
    real_retriever: KeywordRetriever,
    no_match_query: str,
):
    provider = RecordingMockProvider()
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider=provider)

    res = assistant.answer(no_match_query)

    assert provider.calls == []
    assert res.used_fallback is True
    assert res.provider_called is False
    assert res.retrieved_entries == ()
    assert res.retrieved_ids == ()
    assert res.answer == NO_MATCH_FALLBACK_ANSWER
    assert res.provider is None
    assert res.model is None
    assert res.input_tokens == 0
    assert res.output_tokens == 0
    assert res.latency_s == 0.0


@pytest.mark.parametrize("bad_question", [None, 123, True, ["cold brew"], {}])
def test_invalid_question_types_raise_type_error_before_retrieval(
    real_retriever: KeywordRetriever,
    bad_question,
):
    spy = SpyRetriever(real_retriever)
    provider = RecordingMockProvider()
    assistant = BrewBuddyAssistant(retriever=spy, provider=provider)

    with pytest.raises(TypeError):
        assistant.answer(bad_question)

    assert spy.calls == []
    assert provider.calls == []


@pytest.mark.parametrize("empty_question", ["", "   ", "\n\t  "])
def test_empty_questions_raise_value_error_before_retrieval(
    real_retriever: KeywordRetriever,
    empty_question: str,
):
    spy = SpyRetriever(real_retriever)
    provider = RecordingMockProvider()
    assistant = BrewBuddyAssistant(retriever=spy, provider=provider)

    with pytest.raises(ValueError):
        assistant.answer(empty_question)

    assert spy.calls == []
    assert provider.calls == []


def test_top_k_validation_enforces_max_three_entries(real_retriever: KeywordRetriever):
    for bad_type in (True, False, "3", 2.5, None):
        with pytest.raises(TypeError):
            BrewBuddyAssistant(retriever=real_retriever, top_k=bad_type)  # type: ignore[arg-type]
    for bad_val in (0, -1, 4):
        with pytest.raises(ValueError):
            BrewBuddyAssistant(retriever=real_retriever, top_k=bad_val)


@pytest.mark.parametrize(
    "provider_exc",
    [
        RateLimitError("Rate limited", provider="gemini", status_code=429, retry_after=15.0),
        QuotaExhaustedError("Daily quota exhausted", provider="gemini", status_code=429),
        BudgetExceededError("Budget cap reached", provider="gemini"),
        AuthenticationError("Invalid API key", provider="gemini", status_code=401),
        ProviderNetworkError("Connection timed out", provider="gemini"),
    ],
)
def test_provider_errors_propagate_without_masking(
    real_retriever: KeywordRetriever,
    provider_exc: Exception,
):
    provider = RecordingMockProvider(error=provider_exc)
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider=provider)

    with pytest.raises(type(provider_exc)) as exc_info:
        assistant.answer("How do I prepare cold brew at home?")

    assert exc_info.value is provider_exc
    assert len(provider.calls) == 1


def test_unexpected_programming_errors_are_not_hidden(real_retriever: KeywordRetriever):
    provider = RecordingMockProvider(error=RuntimeError("unexpected bug"))
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider=provider)

    with pytest.raises(RuntimeError, match="unexpected bug"):
        assistant.answer("How do I prepare cold brew at home?")


@pytest.mark.parametrize(
    "bad_result",
    [
        None,
        object(),
        "plain string",
        LLMResult("gemini", "gemini-3.5-flash-lite", "", 10, 0, 0.1),
        LLMResult("gemini", "gemini-3.5-flash-lite", "   \n\t", 10, 0, 0.1),
        LLMResult("", "gemini-3.5-flash-lite", "Valid text", 10, 5, 0.1),
        LLMResult("gemini", "", "Valid text", 10, 5, 0.1),
        LLMResult("gemini", "gemini-3.5-flash-lite", "Valid text", -1, 5, 0.1),
        LLMResult("gemini", "gemini-3.5-flash-lite", "Valid text", 10, True, 0.1),  # type: ignore[arg-type]
        LLMResult("gemini", "gemini-3.5-flash-lite", "Valid text", 10, 5, math.nan),
        LLMResult("gemini", "gemini-3.5-flash-lite", "Valid text", 10, 5, -0.5),
    ],
)
def test_invalid_or_empty_model_responses_raise_invalid_response_error(
    real_retriever: KeywordRetriever,
    bad_result,
):
    provider = RecordingMockProvider(response=bad_result)
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider=provider)

    with pytest.raises(InvalidResponseError):
        assistant.answer("How do I prepare cold brew at home?")


def test_missing_provider_token_metadata_is_preserved(real_retriever: KeywordRetriever):
    provider = RecordingMockProvider(
        response=LLMResult(
            provider="gemini",
            model="gemini-3.5-flash-lite",
            text="  Keep refrigerated at 2-6°C and finish within 7 days.  ",
            input_tokens=None,
            output_tokens=None,
            latency_s=0.25,
        )
    )
    res = answer_question(
        "How long does your cold brew last after opening?",
        retriever=real_retriever,
        provider=provider,
    )

    assert res.answer == "Keep refrigerated at 2-6°C and finish within 7 days."
    assert res.input_tokens is None
    assert res.output_tokens is None
    assert res.retrieved_ids == ("kb-001",)


def test_existing_gemini_live_calls_disabled_safeguard_is_preserved(
    tmp_path: Path,
    real_retriever: KeywordRetriever,
):
    tracker = QuotaTracker(tmp_path / "quota_state.json", create_if_missing=True)
    gemini = GeminiProvider(
        api_key="dummy-test-key",
        model="gemini-3.5-flash-lite",
        quota_limits=QuotaLimits(
            requests_per_minute=10,
            requests_per_day=500,
            tokens_per_minute=250_000,
            tokens_per_day=1_000_000,
            max_output_tokens=512,
        ),
        quota_tracker=tracker,
        pricing_inr=PricingRatesINR(input_per_1m_inr=10.0, output_per_1m_inr=40.0),
        max_budget_inr=0.0,
        allow_live_api_calls=False,
        client=object(),
    )
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider=gemini)

    with pytest.raises(LiveCallsDisabledError):
        assistant.answer("How do I prepare cold brew at home?")


def test_default_factory_provider_is_resolved_lazily(
    monkeypatch: pytest.MonkeyPatch,
    real_retriever: KeywordRetriever,
):
    factory_calls: list[str | None] = []
    mock_provider = RecordingMockProvider()

    def fake_create_provider(*, provider_name: str | None = None):
        factory_calls.append(provider_name)
        return mock_provider

    monkeypatch.setattr("part_b.assistant.create_provider", fake_create_provider)
    assistant = BrewBuddyAssistant(retriever=real_retriever, provider_name="gemini")

    # No-match queries should not trigger provider construction.
    fallback = assistant.answer("Who won the IPL?")
    assert fallback.used_fallback is True
    assert factory_calls == []

    # Matched queries lazily invoke create_provider once and reuse the instance.
    first = assistant.answer("How do I prepare cold brew at home?")
    second = assistant.answer("How long does your cold brew last after opening?")
    assert first.provider_called is True
    assert second.provider_called is True
    assert factory_calls == ["gemini"]
    assert len(mock_provider.calls) == 2
