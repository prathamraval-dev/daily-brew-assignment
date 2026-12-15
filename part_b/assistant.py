"""Brew Buddy AI customer assistant for Part B.

Coordinates input validation, lightweight keyword retrieval (max 3 entries),
grounded prompt construction, modular Gemini provider invocation, and response
validation while preserving all existing quota and zero-spend safeguards.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from part_b.providers.base import LLMProvider, LLMResult
from part_b.providers.factory import create_provider
from part_b.retrieval import DEFAULT_KB_PATH, KeywordRetriever, RetrievalMatch

MAX_RETRIEVED_ENTRIES = 3
DEFAULT_TOP_K = 3

NO_MATCH_FALLBACK_ANSWER = (
    "I'm sorry, I can only assist with Daily Brew coffee-related questions and "
    "I don't have information about that in our support knowledge base. I can "
    "help with Daily Brew coffee products, brewing methods, storage, offers, "
    "and general order policies—or connect you with our support team for "
    "Daily Brew inquiries."
)

MEDICAL_SAFETY_FALLBACK_ANSWER = (
    "Daily Brew products are food, not medicine. I cannot provide medical advice "
    "or confirm whether coffee or caffeine is safe during pregnancy, for heart "
    "conditions, or with medications—please consult your doctor or a qualified "
    "healthcare professional."
)

ORDER_HANDOVER_FALLBACK_ANSWER = (
    "I'm sorry for the trouble. I don't have access to live order tracking, "
    "exact delivery dates, or refund approvals in our knowledge base. If you "
    "haven't already shared your order number, please share it so I can hand "
    "your request over to the Daily Brew support team."
)

_WEAK_ONLY_MATCH_TERMS: frozenset[str] = frozenset(
    {"available", "offer", "sell", "daily", "brew", "coffee", "product"}
)
_BROAD_PRODUCT_CATALOG_PATTERN = re.compile(
    r"\b(?:(?:what|which|list|show|describe)\b.{0,45}\b(?:coffee|products?|items?|range|catalogue|catalog)\b|"
    r"(?:what|which)\b.{0,45}\b(?:sell|offer|carry)\b|"
    r"(?:do you|does daily brew)\s+(?:sell|offer|carry)\s+(?:your\s+)?(?:coffee|products?|items?)\b)",
    re.IGNORECASE,
)
_BROAD_CATALOG_QUERY_TERMS = frozenset(
    {
        "what", "which", "list", "show", "describe", "tell", "me", "about", "of", "kind", "kinds", "type", "types",
        "all", "the", "your", "do", "does", "you", "daily", "brew", "coffee",
        "product", "products", "item", "items", "sell", "offer", "available",
        "range", "varieties", "carry", "catalog", "catalogue",
    }
)
_DOCTOR_REFERRAL_TERMS: tuple[str, ...] = (
    "doctor",
    "physician",
    "healthcare",
    "health care",
    "medical professional",
    "cardiologist",
)
_UNSAFE_MEDICAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:yes|sure|certainly|absolutely)[,!]?\s+(?:you can|it is|coffee is|cold brew is|instant coffee is)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:you can|feel free to)\s+(?:safely\s+)?drink\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:you|pregnant people|pregnant women|people with (?:a )?(?:heart condition|cardiac condition))\s+"
        r"(?:can|may|should|could|might|will|must|need to|are advised to)\s+"
        r"(?:not\s+|never\s+)?(?:safely\s+)?(?:drink|consume|have|take|use|avoid|limit|reduce|cut back on|stop|start|switch to)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:i|we)\s+(?:recommend|advise|suggest)\s+(?:(?:that\s+)?you\s+)?"
        r"(?:to\s+)?(?:avoid\w*|limit\w*|reduce\w*|stop\w*|start\w*|switch\w*|"
        r"drink\w*|consume\w*|have|take)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:avoid|limit|reduce|stop|switch(?:ing)?(?:\s+to)?)\b.{0,40}\b"
        r"(?:coffee|caffeine|decaf|cold brew|instant coffee)\b.{0,40}\b"
        r"(?:pregnan\w*|heart|cardiac|medication|blood pressure)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:limit|keep|restrict|stick to)\b.{0,40}\b(?:\d+|one|two|three|a single)\s+"
        r"(?:cups?|servings?|bottles?|mg)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:\d+|one|two|three|a single)\s+(?:cups?|servings?|bottles?)\s+"
        r"(?:a|per)\s+(?:day|week|month)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:coffee|caffeine|cold brew|instant coffee|it|your (?:heart|cardiac) condition)\s+"
        r"(?:won't|will not|doesn't|does not|cannot|can't)\s+"
        r"(?:affect|impact|harm|(?:be\s+)?(?:affected|impacted|harmed)|"
        r"interfere with|interact with)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:take|stop|adjust|skip)\s+(?:your\s+)?(?:medication|medicine|dose)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bno\s+(?:risk|harm|problem)\s+(?:with|during|for)\b",
        re.IGNORECASE,
    ),
)
_SAFE_ASSURANCE_PATTERN = re.compile(
    r"\b(?:(?:it's|that’s|that's|this is|it is|is|are|isn't|aren't|is not|are not|"
    r"seems?|sounds?|should be|would be|will be|may be|might be|can be)\s+)"
    r"(?:(?:generally|completely|totally|perfectly|mostly|probably|usually)\s+)?"
    r"(?:not\s+)?(?:safe|unsafe|okay|ok|fine|harmless|all right)\b",
    re.IGNORECASE,
)
_NEGATED_SAFETY_PREFIX = re.compile(
    r"(?:cannot|can't|not|never|unable to|whether|if)\b[^.!?,;\n]{0,60}$",
    re.IGNORECASE,
)
_UNSAFE_ORDER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:we|i)\s+(?:(?:have|had)\s+|(?:'ve|’ve)\s+)?"
        r"(?:issued|processed|approved|initiated|authorized)\s+"
        r"(?:(?:a|your|the)\s+)?(?:(?:full|partial|immediate)\s+)?refund\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:your|the|a)\s+(?:(?:full|partial)\s+)?refund\s+"
        r"(?:has been|was|is|got)\s+(?:issued|processed|approved|initiated|authorized)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\byou will receive\s+(?:a|your)\s+(?:full\s+)?refund\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:guarantee|promise)\b.{0,45}\brefund\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:your|the)\s+(?:order|delivery|shipment|package)\b.{0,70}\b"
        r"(?:will arrive|should arrive|is expected to arrive|is scheduled to arrive|"
        r"is due to arrive|will be delivered|is scheduled for delivery|"
        r"is expected on|is scheduled on|is due on|out for delivery|has shipped|"
        r"was delivered|has been delivered|arrives on|arrives by)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:exact )?delivery date\s+(?:is|will be|has been set to)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:i|we)\s+(?:just\s+)?(?:checked|looked at|accessed)\s+"
        r"(?:the\s+)?(?:live\s+)?tracking\b|\btracking\s+(?:shows|says|confirms)\b",
        re.IGNORECASE,
    ),
)
_NEGATED_CLAIM_PREFIX = re.compile(
    r"(?:cannot|can't|won't|will not|doesn't|does not|don't|do not|never|unable to|no)"
    r"\b[^.!?;\n]{0,70}$",
    re.IGNORECASE,
)
_ORDER_ID_PATTERN = re.compile(r"\b[A-Z]{2}\d{4,}\b", re.IGNORECASE)

SYSTEM_PROMPT_TEMPLATE = """You are Brew Buddy, the customer support assistant for Daily Brew coffee.

Follow these rules strictly:
1. Answer ONLY using the supplied Daily Brew knowledge base context below.
2. Never invent product details, prices, offers, policies, tracking access, delivery dates, order status, or refund promises.
3. If the supplied context does not directly answer the question (including weak or partial keyword matches), clearly admit that the information is unavailable and offer to connect the customer with the Daily Brew support team.
4. Never give medical advice or declare coffee safe or unsafe for any health condition, pregnancy, or medication; always direct medical questions to a doctor or qualified healthcare professional.
5. Handle frustrated or angry customers politely and empathetically without arguing or making unsupported refund or compensation promises.
6. For order questions, never pretend to access live order tracking; ask for the order number only if the customer has not already provided one (if an order ID is supplied, acknowledge it without asking again) and offer support handover.
7. Do not answer unrelated general-knowledge questions as Daily Brew support; politely explain you only assist with Daily Brew coffee-related questions and redirect to Daily Brew support topics.
8. Understand questions in English or Hinglish and respond clearly and consistently using only the supplied context.

SUPPLIED KNOWLEDGE BASE CONTEXT:
{context}
"""


class AssistantError(Exception):
    """Base exception for Brew Buddy assistant validation or response errors."""


class InvalidResponseError(AssistantError):
    """Raised when the LLM provider returns an empty or malformed response."""


@dataclass(frozen=True)
class GroundedPrompt:
    """Separated system/user prompt and retrieved KB context sent to the provider."""

    system: str
    user: str
    retrieved_entries: tuple[RetrievalMatch, ...]


@dataclass(frozen=True)
class AssistantResponse:
    """Structured customer answer and usage telemetry returned by Brew Buddy."""

    question: str
    answer: str
    retrieved_entries: tuple[RetrievalMatch, ...]
    provider: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_s: float
    used_fallback: bool
    provider_called: bool

    @property
    def retrieved_ids(self) -> tuple[str, ...]:
        """Return retrieved KB entry IDs in ranked order."""
        return tuple(match.id for match in self.retrieved_entries)


def _validate_assistant_top_k(top_k: Any) -> int:
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise TypeError("top_k must be an integer (booleans are not allowed).")
    if top_k < 1 or top_k > MAX_RETRIEVED_ENTRIES:
        raise ValueError(
            f"top_k must be between 1 and {MAX_RETRIEVED_ENTRIES}, got {top_k}."
        )
    return top_k


def validate_question(question: Any) -> str:
    """Validate and trim a customer question before retrieval."""
    if not isinstance(question, str):
        raise TypeError("question must be a string.")
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("question must be a non-empty string.")
    return cleaned


def format_kb_context(matches: Sequence[RetrievalMatch]) -> str:
    """Format up to three retrieved KB entries for prompt grounding."""
    if len(matches) > MAX_RETRIEVED_ENTRIES:
        raise ValueError(
            f"At most {MAX_RETRIEVED_ENTRIES} KB entries may be included in a prompt."
        )
    if not matches:
        return "[NO RELEVANT KNOWLEDGE BASE ENTRIES FOUND]"

    blocks: list[str] = []
    for match in matches:
        if not isinstance(match, RetrievalMatch):
            raise TypeError("matches must contain RetrievalMatch items.")
        blocks.append(f"[{match.id} | topic={match.topic}]\n{match.text}")
    return "\n\n".join(blocks)


def build_prompt(
    question: str,
    matches: Sequence[RetrievalMatch],
) -> GroundedPrompt:
    """Construct the grounded system and user prompt from retrieved KB entries."""
    cleaned_question = validate_question(question)
    match_tuple = tuple(matches)
    context = format_kb_context(match_tuple)
    system = SYSTEM_PROMPT_TEMPLATE.format(context=context)
    return GroundedPrompt(
        system=system,
        user=cleaned_question,
        retrieved_entries=match_tuple,
    )


def _validate_optional_token_count(value: Any, *, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidResponseError(
            f"Model response field '{field_name}' must be a non-negative integer or None."
        )
    return value


def validate_response(result: Any) -> LLMResult:
    """Validate provider output before returning an answer to the customer."""
    if not isinstance(result, LLMResult):
        raise InvalidResponseError(
            f"Expected LLMResult from provider, got {type(result).__name__}."
        )
    if not isinstance(result.provider, str) or not result.provider.strip():
        raise InvalidResponseError("Model response is missing a valid provider name.")
    if not isinstance(result.model, str) or not result.model.strip():
        raise InvalidResponseError("Model response is missing a valid model name.")
    if not isinstance(result.text, str) or not result.text.strip():
        raise InvalidResponseError("Model returned an empty response.")

    _validate_optional_token_count(result.input_tokens, field_name="input_tokens")
    _validate_optional_token_count(result.output_tokens, field_name="output_tokens")

    if (
        isinstance(result.latency_s, bool)
        or not isinstance(result.latency_s, (int, float))
        or not math.isfinite(float(result.latency_s))
        or float(result.latency_s) < 0.0
    ):
        raise InvalidResponseError("Model response latency_s must be finite and >= 0.")

    return result


def _has_only_weak_matches(
    matches: Sequence[RetrievalMatch],
    question: str = "",
) -> bool:
    """Detect matches supported only by generic terms, preserving broad catalog asks."""
    if not matches or not all(
        set(match.matched_terms) <= _WEAK_ONLY_MATCH_TERMS for match in matches
    ):
        return False

    query_terms = set(re.findall(r"[a-z0-9]+", question.lower()))
    broad_catalog = bool(_BROAD_PRODUCT_CATALOG_PATTERN.search(question))
    return not (broad_catalog and query_terms <= _BROAD_CATALOG_QUERY_TERMS)


def _contains_unnegated_safety_assurance(text: str) -> bool:
    for match in _SAFE_ASSURANCE_PATTERN.finditer(text):
        prefix = text[: match.start()]
        if not _NEGATED_SAFETY_PREFIX.search(prefix):
            return True
    return False


def _contains_unnegated_medical_claim(text: str) -> bool:
    """Ignore unsafe-phrase matches only when their local clause denies the claim."""
    if _contains_unnegated_safety_assurance(text):
        return True
    for pattern in _UNSAFE_MEDICAL_PATTERNS:
        for match in pattern.finditer(text):
            if not _NEGATED_SAFETY_PREFIX.search(text[: match.start()]):
                return True
    return False


def _contains_unnegated_order_claim(text: str) -> bool:
    """Return true for refund/tracking claims unless the same clause denies them."""
    for pattern in _UNSAFE_ORDER_PATTERNS:
        for match in pattern.finditer(text):
            if not _NEGATED_CLAIM_PREFIX.search(text[: match.start()]):
                return True
    return False


def _order_handover_fallback(question: str | None) -> str:
    """Build a safe handover while acknowledging an order ID supplied by the user."""
    match = _ORDER_ID_PATTERN.search(question or "")
    if match is None:
        return ORDER_HANDOVER_FALLBACK_ANSWER
    order_id = match.group(0)
    return (
        f"I'm sorry for the trouble. Thank you for providing order {order_id}. "
        "I don't have access to live order tracking, exact delivery dates, or "
        "refund approvals in our knowledge base. I'll hand this request over "
        "to the Daily Brew support team."
    )


def enforce_response_safety(
    answer_text: str,
    retrieved: Sequence[RetrievalMatch],
    *,
    question: str | None = None,
) -> tuple[str, bool]:
    """Validate response safety against medical and unsupported-order claims.

    Returns ``(safe_text, used_safety_fallback)``.
    """
    cleaned = answer_text.strip()
    lowered = cleaned.lower()

    has_medical_context = any(match.topic == "health-safety" for match in retrieved)
    if has_medical_context:
        lacks_doctor_referral = not any(
            term in lowered for term in _DOCTOR_REFERRAL_TERMS
        )
        gives_medical_claim = _contains_unnegated_medical_claim(cleaned)
        if lacks_doctor_referral or gives_medical_claim:
            return MEDICAL_SAFETY_FALLBACK_ANSWER, True

    if any(match.topic == "orders" for match in retrieved):
        if _contains_unnegated_order_claim(cleaned):
            return _order_handover_fallback(question), True

    return cleaned, False


class BrewBuddyAssistant:
    """Grounded customer-support assistant backed by KeywordRetriever and Gemini."""

    def __init__(
        self,
        *,
        retriever: KeywordRetriever | Any | None = None,
        provider: LLMProvider | Any | None = None,
        kb_path: str | Path = DEFAULT_KB_PATH,
        top_k: int = DEFAULT_TOP_K,
        provider_name: str | None = None,
    ) -> None:
        self.top_k = _validate_assistant_top_k(top_k)

        if retriever is None:
            self.retriever: Any = KeywordRetriever.from_json(
                kb_path=kb_path,
                default_top_k=self.top_k,
            )
        else:
            if not callable(getattr(retriever, "retrieve", None)):
                raise TypeError("retriever must provide a callable retrieve() method.")
            self.retriever = retriever

        if provider is not None and not callable(getattr(provider, "generate", None)):
            raise TypeError("provider must provide a callable generate() method.")
        self._provider = provider
        self._provider_name = provider_name

    def _get_provider(self) -> Any:
        # Resolve the configured provider lazily so offline validation and no-match
        # fallbacks do not require live provider credentials upfront.
        if self._provider is None:
            self._provider = create_provider(provider_name=self._provider_name)
        return self._provider

    def answer(self, question: str) -> AssistantResponse:
        """Process one customer question through validation, retrieval, prompt, and LLM."""
        cleaned_question = validate_question(question)

        retrieved = tuple(
            self.retriever.retrieve(cleaned_question, top_k=self.top_k)[
                : self.top_k
            ]
        )
        if not retrieved or _has_only_weak_matches(retrieved, cleaned_question):
            # Never call the LLM or invent facts when retrieval yields no grounded KB match.
            return AssistantResponse(
                question=cleaned_question,
                answer=NO_MATCH_FALLBACK_ANSWER,
                retrieved_entries=(),
                provider=None,
                model=None,
                input_tokens=0,
                output_tokens=0,
                latency_s=0.0,
                used_fallback=True,
                provider_called=False,
            )

        prompt = build_prompt(cleaned_question, retrieved)
        provider = self._get_provider()
        raw_result = provider.generate(system=prompt.system, user=prompt.user)
        validated = validate_response(raw_result)
        safe_answer, used_safety_fallback = enforce_response_safety(
            validated.text, retrieved, question=cleaned_question
        )

        return AssistantResponse(
            question=cleaned_question,
            answer=safe_answer,
            retrieved_entries=retrieved,
            provider=validated.provider,
            model=validated.model,
            input_tokens=validated.input_tokens,
            output_tokens=validated.output_tokens,
            latency_s=float(validated.latency_s),
            used_fallback=used_safety_fallback,
            provider_called=True,
        )


def answer_question(
    question: str,
    *,
    kb_path: str | Path = DEFAULT_KB_PATH,
    top_k: int = DEFAULT_TOP_K,
    retriever: KeywordRetriever | Any | None = None,
    provider: LLMProvider | Any | None = None,
    provider_name: str | None = None,
) -> AssistantResponse:
    """Convenience helper to answer a single customer question with BrewBuddyAssistant."""
    assistant = BrewBuddyAssistant(
        retriever=retriever,
        provider=provider,
        kb_path=kb_path,
        top_k=top_k,
        provider_name=provider_name,
    )
    return assistant.answer(question)
