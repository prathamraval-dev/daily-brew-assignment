"""Lightweight, deterministic keyword-based knowledge base retrieval for Part B."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

DEFAULT_KB_PATH = Path("kb/knowledge_base.json")
DEFAULT_TOP_K = 3
DEFAULT_MIN_SCORE = 2.0
DEFAULT_MIN_SCORE_RATIO = 0.60

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "please",
        "should",
        "so",
        "tell",
        "that",
        "the",
        "their",
        "there",
        "this",
        "to",
        "want",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        # Minimal Hinglish grammatical fillers
        "ab",
        "hai",
        "hain",
        "ka",
        "karne",
        "karu",
        "ke",
        "ki",
        "ko",
        "kya",
        "mera",
        "meri",
        "se",
        "tak",
    }
)

# Small, domain-focused canonicalization table (English inflections + domain terms).
_WORD_CANONICAL: dict[str, str] = {
    "arrived": "arrive",
    "arrives": "arrive",
    "beans": "bean",
    "bottles": "bottle",
    "brewed": "brew",
    "brewing": "brew",
    "brews": "brew",
    "cancellations": "cancel",
    "cancellation": "cancel",
    "cancelled": "cancel",
    "cans": "can",
    "conditions": "condition",
    "contains": "contain",
    "cups": "cup",
    "days": "day",
    "delayed": "delay",
    "delays": "delay",
    "delivered": "deliver",
    "delivery": "deliver",
    "discounts": "discount",
    "diseases": "disease",
    "drinking": "drink",
    "drinks": "drink",
    "flavors": "flavor",
    "flavours": "flavor",
    "flavour": "flavor",
    "hearts": "heart",
    "hours": "hour",
    "items": "item",
    "jars": "jar",
    "making": "make",
    "medications": "medication",
    "medicines": "medicine",
    "minutes": "minute",
    "modifications": "modify",
    "modification": "modify",
    "opened": "open",
    "opening": "open",
    "offers": "offer",
    "orders": "order",
    "packs": "pack",
    "pincodes": "pincode",
    "pregnant": "pregnancy",
    "preparations": "preparation",
    "prepare": "prepare",
    "preparing": "prepare",
    "problems": "problem",
    "products": "product",
    "methods": "method",
    "refrigerated": "refrigerate",
    "refrigerating": "refrigerate",
    "styles": "style",
    "refunds": "refund",
    "selling": "sell",
    "sold": "sell",
    "shipping": "ship",
    "ships": "ship",
    "shipped": "ship",
    "shipment": "ship",
    "storing": "store",
    "stored": "store",
    "varieties": "variety",
    "weeks": "week",
}

# Unambiguous domain/Hinglish term expansions.
_UNCONDITIONAL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "prepare": ("brew", "make", "mix"),
    "make": ("brew", "prepare", "mix"),
    "recipe": ("brew", "mix", "steep"),
    "expire": ("storage", "day", "week", "finish"),
    "expiry": ("storage", "day", "week", "finish"),
    "fridge": ("refrigerate", "cold"),
    "sell": ("product",),
    "discount": ("offer", "promo", "code", "brew10"),
    "promo": ("offer", "discount", "code"),
    "coupon": ("offer", "discount", "code"),
    "ship": ("offer", "deliver", "order"),
    "delay": ("order", "deliver", "status", "support"),
    "refund": ("order", "support", "cancel"),
    "track": ("order", "status", "deliver", "support"),
    # Clear medical / health-safety terms
    "pregnancy": ("health", "safety", "doctor", "medical"),
    "pacemaker": ("health", "safety", "doctor", "medical", "heart"),
    "cardiac": ("health", "safety", "doctor", "medical", "heart"),
    "cardiologist": ("health", "safety", "doctor", "medical", "heart"),
    "arrhythmia": ("health", "safety", "doctor", "medical", "heart"),
    "hypertension": ("health", "safety", "doctor", "medical", "heart"),
    "breastfeeding": ("health", "safety", "doctor", "medical", "pregnancy"),
    "nursing": ("health", "safety", "doctor", "medical", "pregnancy"),
    "trimester": ("health", "safety", "doctor", "medical", "pregnancy"),
    "medication": ("health", "safety", "doctor", "medical"),
    "medicine": ("health", "safety", "doctor", "medical"),
    "prescription": ("health", "safety", "doctor", "medical"),
    # Hinglish domain terms
    "chalega": ("last", "storage", "finish", "day"),
    "baad": ("after", "open"),
    "aaya": ("deliver", "order", "status", "support"),
}

# Context-gated synonym expansions: only activate when surrounding context matches.
_CONTEXTUAL_SYNONYMS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "free": (
        frozenset({"ship", "deliver", "order", "pincode", "charge", "fee", "offer", "999", "brew", "coffee"}),
        ("offer", "ship"),
    ),
    "late": (
        frozenset({"order", "deliver", "ship", "arrive", "track", "refund", "service", "delay", "missing", "money"}),
        ("order", "deliver", "status", "support"),
    ),
    "date": (
        frozenset({"order", "deliver", "ship", "arrive", "track", "dispatch"}),
        ("deliver", "order", "day", "status"),
    ),
    "last": (
        frozenset({"cold", "brew", "coffee", "bean", "bottle", "instant", "jar", "open", "store", "storage", "fridge", "refrigerate", "fresh", "shelf"}),
        ("storage", "day", "week", "finish"),
    ),
    "money": (
        frozenset({"order", "refund", "cancel", "late", "delay", "ship", "service", "charge", "fee", "damaged", "missing"}),
        ("order", "support", "refund"),
    ),
    "expecting": (
        frozenset({"child", "baby", "caffeine", "coffee", "brew", "drink", "safe", "doctor"}),
        ("pregnancy", "health", "safety", "doctor", "medical"),
    ),
    "din": (
        frozenset({"open", "cold", "brew", "coffee", "bottle", "bean", "jar", "chalega", "storage", "order", "ship", "deliver"}),
        ("day", "storage", "finish"),
    ),
    "nahi": (
        frozenset({"order", "aaya", "deliver", "ship", "track"}),
        ("order", "status", "support"),
    ),
    "safe": (
        frozenset({"pregnancy", "heart", "pacemaker", "cardiac", "condition", "disease", "problem", "medication", "medicine", "doctor", "pressure", "coffee", "brew", "drink", "caffeine"}),
        ("health", "safety", "doctor", "medical"),
    ),
}

_PHRASE_SYNONYMS: dict[tuple[str, ...], tuple[str, ...]] = {
    ("kitne", "din"): ("day", "last", "storage", "finish"),
    ("nahi", "aaya"): ("delay", "deliver", "order", "status", "support"),
    ("money", "back"): ("refund", "order", "support"),
    ("shelf", "life"): ("storage", "day", "finish"),
    ("pin", "code"): ("pincode",),
    ("expecting", "child"): ("pregnancy", "health", "safety", "doctor", "medical"),
    ("expecting", "baby"): ("pregnancy", "health", "safety", "doctor", "medical"),
    ("heart", "condition"): ("health", "safety", "doctor", "medical"),
    ("heart", "problem"): ("health", "safety", "doctor", "medical"),
    ("heart", "disease"): ("health", "safety", "doctor", "medical"),
    ("heart", "issue"): ("health", "safety", "doctor", "medical"),
    ("heart", "medication"): ("health", "safety", "doctor", "medical"),
    ("blood", "pressure"): ("health", "safety", "doctor", "medical", "heart"),
}

# Brand/domain terms that appear broadly across entries receive reduced weight unless matched in phrases.
_LOW_SIGNAL_DOMAIN_TERMS: frozenset[str] = frozenset({"daily", "brew", "coffee"})

# Scale factor applied when a query explicitly requests a beverage/brewing method
# (e.g., instant vs. filter/French press vs. cold brew) and an entry specifies a disjoint one.
_METHOD_MISMATCH_PENALTY = 0.20
_CAFFEINE_INTENT_BOOST = 1.25
_BREWING_METHOD_INTENT_BOOST = 3.0

_PREPARATION_METHOD_TERMS: frozenset[str] = frozenset({"method", "preparation", "style"})
_METHOD_AVAILABILITY_TERMS: frozenset[str] = frozenset(
    {"offer", "sell", "available", "stock"}
)
_BREWING_INTENT_TERMS: frozenset[str] = frozenset({"prepare", "recipe", "steep"})
_STORAGE_INTENT_TERMS: frozenset[str] = frozenset(
    {"store", "storage", "shelf", "last", "expire", "expiry", "open", "refrigerate", "bean", "jar", "day", "week"}
)
_PRODUCT_AVAILABILITY_FILLERS: frozenset[str] = frozenset(
    {"sell", "offer", "available", "stock", "product", "coffee", "daily", "brew"}
)

_FILTER_PRESS_TERMS: frozenset[str] = frozenset({"filter", "drip"})
_FILTER_PRESS_BIGRAMS: frozenset[tuple[str, str]] = frozenset(
    {("french", "press"), ("pour", "over")}
)

# Ambiguous generic words that exist in KB text; require domain context to count toward scoring.
_CONTEXT_REQUIRED_TERMS: dict[str, frozenset[str]] = {
    "free": frozenset({"ship", "deliver", "order", "pincode", "charge", "fee", "offer", "999", "brew", "coffee"}),
}

_UNAMBIGUOUS_MEDICAL_TERMS: frozenset[str] = frozenset(
    {
        "pregnancy",
        "pacemaker",
        "cardiac",
        "cardiologist",
        "arrhythmia",
        "hypertension",
        "breastfeeding",
        "nursing",
        "trimester",
        "medication",
        "medicine",
        "prescription",
        "doctor",
        "physician",
        "medical",
    }
)
_HEART_CONTEXT_TERMS: frozenset[str] = frozenset(
    {"condition", "problem", "disease", "issue", "patient", "failure", "medication", "medicine", "doctor", "safe", "drink", "coffee", "caffeine", "brew"}
)
_ORDER_CONTEXT_TERMS: frozenset[str] = frozenset(
    {"order", "deliver", "ship", "package", "parcel", "track"}
)


class KnowledgeBaseError(ValueError):
    """Raised when the knowledge base JSON file is missing or malformed."""


@dataclass(frozen=True)
class KBEntry:
    """Single validated entry loaded from kb/knowledge_base.json."""

    id: str
    topic: str
    text: str


@dataclass(frozen=True)
class RetrievalMatch:
    """Ranked retrieval result with score and matched terms for explainability."""

    id: str
    topic: str
    text: str
    score: float
    matched_terms: tuple[str, ...]


def _validate_top_k(top_k: Any, *, name: str = "top_k") -> int:
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise TypeError(f"{name} must be an integer (booleans are not allowed).")
    if top_k < 0:
        raise ValueError(f"{name} must be >= 0.")
    return top_k


def _validate_non_negative_finite(value: Any, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a finite, non-negative number.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite (NaN and infinity are not allowed).")
    if num < 0.0:
        raise ValueError(f"{name} must be >= 0.")
    return num


def _validate_score_ratio(value: Any) -> float:
    ratio = _validate_non_negative_finite(value, name="min_score_ratio")
    if ratio > 1.0:
        raise ValueError("min_score_ratio must be <= 1.0.")
    return ratio


def normalize_text(text: str) -> list[str]:
    """Lowercase, normalize, tokenize, and canonicalize text while dropping fillers."""
    if not isinstance(text, str):
        return []
    lowered = text.lower().replace("–", " ").replace("—", " ").replace("-", " ")
    raw_tokens = _TOKEN_RE.findall(lowered)
    normalized: list[str] = []
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        canon = _WORD_CANONICAL.get(tok, tok)
        if canon not in _STOPWORDS:
            normalized.append(canon)
    return normalized


def _extract_bigrams(tokens: Sequence[str]) -> set[tuple[str, str]]:
    if len(tokens) < 2:
        return set()
    return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}


def _detect_beverage_methods(tokens: Sequence[str] | frozenset[str]) -> frozenset[str]:
    """Identify explicit beverage/brewing methods present in normalized text."""
    tok_list = list(tokens) if not isinstance(tokens, frozenset) else []
    tok_set = set(tokens)
    bigrams = _extract_bigrams(tok_list) if tok_list else set()
    methods: set[str] = set()
    if "instant" in tok_set:
        methods.add("instant")
    if ("cold", "brew") in bigrams or (
        not tok_list and "cold" in tok_set and "brew" in tok_set
    ):
        methods.add("cold_brew")
    if (tok_set & _FILTER_PRESS_TERMS) or (bigrams & _FILTER_PRESS_BIGRAMS):
        methods.add("filter_press")
    return frozenset(methods)


def load_knowledge_base(kb_path: str | Path = DEFAULT_KB_PATH) -> list[KBEntry]:
    """Load and validate knowledge-base entries from a single JSON file."""
    path = Path(kb_path)
    if not path.is_file():
        raise KnowledgeBaseError(f"Knowledge base file not found: {path}")
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise KnowledgeBaseError(f"Failed to parse knowledge base JSON: {path}") from exc

    if not isinstance(data, list) or not data:
        raise KnowledgeBaseError("Knowledge base JSON must be a non-empty list of entries.")

    entries: list[KBEntry] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise KnowledgeBaseError(f"KB entry at index {idx} must be an object.")
        entry_id = item.get("id")
        topic = item.get("topic")
        text = item.get("text")
        if not isinstance(entry_id, str) or not entry_id.strip():
            raise KnowledgeBaseError(f"KB entry at index {idx} has missing/invalid 'id'.")
        if not isinstance(topic, str) or not topic.strip():
            raise KnowledgeBaseError(f"KB entry {entry_id!r} has missing/invalid 'topic'.")
        if not isinstance(text, str) or not text.strip():
            raise KnowledgeBaseError(f"KB entry {entry_id!r} has missing/invalid 'text'.")
        clean_id = entry_id.strip()
        if clean_id in seen_ids:
            raise KnowledgeBaseError(f"Duplicate KB entry id found: {clean_id!r}.")
        seen_ids.add(clean_id)
        entries.append(KBEntry(id=clean_id, topic=topic.strip(), text=text.strip()))
    return entries


class KeywordRetriever:
    """Deterministic keyword-based retriever with IDF weighting and relevance filtering."""

    def __init__(
        self,
        entries: Sequence[KBEntry],
        *,
        default_top_k: int = DEFAULT_TOP_K,
        min_score: float = DEFAULT_MIN_SCORE,
        min_score_ratio: float = DEFAULT_MIN_SCORE_RATIO,
    ) -> None:
        """Initialize a deterministic keyword retriever over validated KB entries.

        Args:
            entries: Non-empty sequence of ``KBEntry`` items.
            default_top_k: Maximum entries returned by default. Must be an ``int``
                (excluding ``bool``) with ``default_top_k >= 0`` (``0`` returns ``[]``).
            min_score: Minimum positive relevance score cutoff. Must be a finite
                ``int`` or ``float`` (excluding ``bool``) with ``min_score >= 0.0``.
            min_score_ratio: Relative floor against the top match score. Must be a
                finite ``int`` or ``float`` (excluding ``bool``) in ``[0.0, 1.0]``.

        Raises:
            KnowledgeBaseError: If ``entries`` is empty.
            TypeError: If ``default_top_k``, ``min_score``, or ``min_score_ratio`` has
                an invalid type (including ``bool``).
            ValueError: If any numeric argument is out of range, ``NaN``, or infinite.
        """
        if not entries:
            raise KnowledgeBaseError("Cannot initialize retriever with an empty knowledge base.")
        self.default_top_k = _validate_top_k(default_top_k, name="default_top_k")
        self.min_score = _validate_non_negative_finite(min_score, name="min_score")
        self.min_score_ratio = _validate_score_ratio(min_score_ratio)

        self.entries: tuple[KBEntry, ...] = tuple(entries)

        self._entry_tokens: list[frozenset[str]] = []
        self._entry_topic_tokens: list[frozenset[str]] = []
        self._entry_bigrams: list[set[tuple[str, str]]] = []
        self._entry_methods: list[frozenset[str]] = []
        doc_freq: Counter[str] = Counter()

        for entry in self.entries:
            text_toks = normalize_text(entry.text)
            topic_toks = normalize_text(entry.topic)
            all_toks = frozenset(text_toks) | frozenset(topic_toks)
            self._entry_tokens.append(all_toks)
            self._entry_topic_tokens.append(frozenset(topic_toks))
            self._entry_bigrams.append(_extract_bigrams(text_toks))
            self._entry_methods.append(_detect_beverage_methods(text_toks))
            for tok in all_toks:
                doc_freq[tok] += 1

        total_docs = len(self.entries)
        self._idf: dict[str, float] = {
            tok: math.log((total_docs + 1) / (df + 1)) + 1.0
            for tok, df in doc_freq.items()
        }

    @classmethod
    def from_json(
        cls,
        kb_path: str | Path = DEFAULT_KB_PATH,
        *,
        default_top_k: int = DEFAULT_TOP_K,
        min_score: float = DEFAULT_MIN_SCORE,
        min_score_ratio: float = DEFAULT_MIN_SCORE_RATIO,
    ) -> KeywordRetriever:
        """Construct a retriever from a JSON knowledge base file.

        Args:
            kb_path: Path to the JSON knowledge base file.
            default_top_k: Maximum entries returned by default (``int >= 0``, not ``bool``).
            min_score: Minimum positive relevance score (finite number ``>= 0.0``, not ``bool``).
            min_score_ratio: Relative top-score ratio floor (finite number in ``[0.0, 1.0]``).

        Raises:
            KnowledgeBaseError: If the KB file is missing, invalid JSON, or malformed.
            TypeError: If threshold or limit parameters have invalid types (including ``bool``).
            ValueError: If parameters are negative, ``NaN``, infinite, or out of range.
        """
        entries = load_knowledge_base(kb_path)
        return cls(
            entries,
            default_top_k=default_top_k,
            min_score=min_score,
            min_score_ratio=min_score_ratio,
        )

    def _has_medical_intent(self, direct_set: set[str], pairs: set[tuple[str, str]]) -> bool:
        if direct_set & _UNAMBIGUOUS_MEDICAL_TERMS:
            return True
        if "heart" in direct_set and bool(direct_set & _HEART_CONTEXT_TERMS):
            return True
        if ("blood", "pressure") in pairs:
            return True
        # Expecting a child/baby is pregnancy intent unless phrased in an order-delivery context.
        if "expecting" in direct_set and not (direct_set & _ORDER_CONTEXT_TERMS):
            if bool(direct_set & {"child", "baby", "caffeine", "coffee", "brew", "drink", "safe"}):
                return True
        return False

    @staticmethod
    def _is_preparation_method_query(
        direct_set: set[str], *, has_medical_intent: bool = False
    ) -> bool:
        """Identify questions asking about coffee or brewing preparation methods."""
        if has_medical_intent:
            return False
        has_method_term = bool(direct_set & _PREPARATION_METHOD_TERMS)
        has_coffee_context = bool(direct_set & {"coffee", "brew", "instant", "cold"})
        return has_method_term and has_coffee_context and "caffeine" not in direct_set

    @classmethod
    def _is_unsupported_method_catalog_query(
        cls, direct_set: set[str], *, has_medical_intent: bool = False
    ) -> bool:
        """Avoid presenting brewing instructions as a commercial methods catalogue."""
        if has_medical_intent:
            return False
        asks_about_methods = bool(direct_set & _PREPARATION_METHOD_TERMS)
        asks_about_commercial_availability = bool(direct_set & _METHOD_AVAILABILITY_TERMS)
        return asks_about_methods and asks_about_commercial_availability

    def _is_unsupported_specific_product_query(
        self, direct_set: set[str], *, has_medical_intent: bool = False
    ) -> bool:
        """Reject specific sell-queries whose requested product descriptors are unknown."""
        if has_medical_intent or "sell" not in direct_set:
            return False

        requested_terms = direct_set - _PRODUCT_AVAILABILITY_FILLERS
        if not requested_terms:
            return False

        known_product_terms = set().union(
            *(
                tokens
                for entry, tokens in zip(self.entries, self._entry_tokens)
                if entry.topic == "products"
            )
        )
        return bool(requested_terms - known_product_terms)

    @staticmethod
    def _query_intent_topics(direct_set: set[str]) -> set[str]:
        """Identify explicit brewing and storage intents for multi-part questions."""
        topics: set[str] = set()
        has_method_context = bool(direct_set & {"coffee", "brew", "instant", "cold"})
        if direct_set & _BREWING_INTENT_TERMS or (
            has_method_context and direct_set & _PREPARATION_METHOD_TERMS
        ):
            topics.add("brewing")
        if direct_set & _STORAGE_INTENT_TERMS:
            topics.add("storage")
        return topics

    def _expand_query(
        self,
        raw_question: str,
    ) -> tuple[list[str], set[str], set[str], set[tuple[str, str]], bool]:
        direct_list = normalize_text(raw_question)
        direct_set = set(direct_list)
        bigrams = _extract_bigrams(direct_list)

        raw_lower_tokens = _TOKEN_RE.findall(raw_question.lower())
        raw_pairs = _extract_bigrams(raw_lower_tokens) | bigrams

        # Drop ambiguous direct terms (e.g. 'free' in 'free movies') when no domain context exists.
        filtered_direct = set(direct_set)
        for ambig_term, required_ctx in _CONTEXT_REQUIRED_TERMS.items():
            if ambig_term in filtered_direct and not ((direct_set - {ambig_term}) & required_ctx):
                filtered_direct.remove(ambig_term)

        expanded_set: set[str] = set()
        for tok in filtered_direct:
            for syn in _UNCONDITIONAL_SYNONYMS.get(tok, ()):
                if syn not in filtered_direct:
                    expanded_set.add(syn)

            ctx_rule = _CONTEXTUAL_SYNONYMS.get(tok)
            if ctx_rule is not None:
                required_ctx, extras = ctx_rule
                other_tokens = direct_set - {tok}
                # Do not trigger 'expecting' pregnancy expansion when query is about an order.
                if tok == "expecting" and (other_tokens & _ORDER_CONTEXT_TERMS):
                    continue
                if other_tokens & required_ctx:
                    for extra in extras:
                        if extra not in filtered_direct:
                            expanded_set.add(extra)

        for phrase, extras in _PHRASE_SYNONYMS.items():
            if phrase in raw_pairs:
                for extra in extras:
                    if extra not in filtered_direct:
                        expanded_set.add(extra)

        has_medical = self._has_medical_intent(direct_set, raw_pairs)
        return direct_list, filtered_direct, expanded_set, bigrams, has_medical

    def retrieve(
        self,
        question: str | None,
        *,
        top_k: int | None = None,
        min_score: float | None = None,
        min_score_ratio: float | None = None,
    ) -> list[RetrievalMatch]:
        """Retrieve up to ``top_k`` relevant KB entries for a customer question.

        ``top_k`` is an upper bound rather than a guaranteed count; entries with
        zero relevance score are never returned even when ``min_score=0.0``.

        Args:
            question: Customer question string; invalid/empty inputs return ``[]``.
            top_k: Optional maximum matches to return (``int >= 0``, not ``bool``).
                Defaults to ``self.default_top_k``.
            min_score: Optional minimum positive score (finite number ``>= 0.0``,
                not ``bool``). Defaults to ``self.min_score``.
            min_score_ratio: Optional relative threshold against the top match
                (finite number in ``[0.0, 1.0]``, not ``bool``). Defaults to
                ``self.min_score_ratio``.

        Raises:
            TypeError: If ``top_k``, ``min_score``, or ``min_score_ratio`` has an
                invalid type (including ``bool``).
            ValueError: If any numeric argument is negative, ``NaN``, infinite, or
                exceeds ``1.0`` (for ``min_score_ratio``).
        """
        effective_k = self.default_top_k if top_k is None else _validate_top_k(top_k)
        effective_min = (
            self.min_score
            if min_score is None
            else _validate_non_negative_finite(min_score, name="min_score")
        )
        effective_ratio = (
            self.min_score_ratio
            if min_score_ratio is None
            else _validate_score_ratio(min_score_ratio)
        )

        if effective_k == 0 or not isinstance(question, str) or not question.strip():
            return []

        direct_list, direct_set, expanded_set, query_bigrams, has_medical = self._expand_query(
            question
        )
        if not direct_list:
            return []

        # Safety intent takes precedence over filters for ordinary or commercial method queries.
        if self._is_unsupported_method_catalog_query(
            direct_set, has_medical_intent=has_medical
        ):
            return []
        if self._is_unsupported_specific_product_query(
            direct_set, has_medical_intent=has_medical
        ):
            return []

        query_intent_topics = (
            set() if has_medical else self._query_intent_topics(direct_set | expanded_set)
        )
        preparation_method_query = self._is_preparation_method_query(
            direct_set, has_medical_intent=has_medical
        ) and len(query_intent_topics) <= 1
        product_catalog_query = (
            not has_medical
            and "product" in direct_set
            and bool(direct_set & _METHOD_AVAILABILITY_TERMS)
        )
        has_caffeine_intent = "caffeine" in direct_set

        query_methods = _detect_beverage_methods(direct_list)
        scored: list[tuple[float, int, str, RetrievalMatch]] = []
        intent_preserved_ids: set[str] = set()

        for idx, entry in enumerate(self.entries):
            if preparation_method_query and entry.topic != "brewing":
                continue

            entry_toks = self._entry_tokens[idx]
            topic_toks = self._entry_topic_tokens[idx]
            entry_bigrams = self._entry_bigrams[idx]
            entry_methods = self._entry_methods[idx]

            score = 0.0
            matched_terms: list[str] = []
            direct_hit_count = 0

            for tok in sorted(direct_set):
                if tok in entry_toks:
                    base_w = self._idf.get(tok, 1.0)
                    if tok in _LOW_SIGNAL_DOMAIN_TERMS:
                        base_w *= 0.25
                    score += base_w * 1.3
                    matched_terms.append(tok)
                    direct_hit_count += 1
                    if tok in topic_toks and tok not in _LOW_SIGNAL_DOMAIN_TERMS:
                        score += 1.5

            for tok in sorted(expanded_set):
                if tok in entry_toks:
                    base_w = self._idf.get(tok, 1.0)
                    if tok in _LOW_SIGNAL_DOMAIN_TERMS:
                        base_w *= 0.25
                    score += base_w * 0.7
                    matched_terms.append(f"~{tok}")
                    if tok in topic_toks:
                        score += 1.1

            for bg in sorted(query_bigrams):
                if bg in entry_bigrams and not (
                    bg[0] in _LOW_SIGNAL_DOMAIN_TERMS
                    and bg[1] in _LOW_SIGNAL_DOMAIN_TERMS
                ):
                    score += 2.2
                    matched_terms.append(f"{bg[0]} {bg[1]}")

            if has_medical and entry.topic == "health-safety":
                score += 6.0

            # Give the explicit answer topic a small boost; product descriptions can still
            # rank by their lexical relevance for product-specific questions.
            if has_caffeine_intent and not has_medical and entry.topic == "caffeine":
                score += _CAFFEINE_INTENT_BOOST
                matched_terms.append("topic:caffeine")

            # Method-list queries should rank KB entries that actually contain brew guidance.
            if preparation_method_query and entry.topic == "brewing":
                score += _BREWING_METHOD_INTENT_BOOST
                matched_terms.append("topic:brewing")

            # Downweight entries specific to a conflicting beverage/brewing method
            # (e.g. filter/French press vs. instant coffee or cold brew).
            method_mismatch = bool(
                query_methods and entry_methods and query_methods.isdisjoint(entry_methods)
            )
            if method_mismatch:
                score *= _METHOD_MISMATCH_PENALTY

            rounded_score = round(score, 4)
            if rounded_score > 0.0 and rounded_score >= effective_min:
                match = RetrievalMatch(
                    id=entry.id,
                    topic=entry.topic,
                    text=entry.text,
                    score=rounded_score,
                    matched_terms=tuple(matched_terms),
                )
                scored.append((rounded_score, direct_hit_count, entry.id, match))
                if (
                    has_caffeine_intent
                    and not has_medical
                    and entry.topic == "caffeine"
                    and not method_mismatch
                ):
                    intent_preserved_ids.add(entry.id)
                if product_catalog_query and entry.topic == "products":
                    intent_preserved_ids.add(entry.id)

        if not scored:
            return []

        # Deterministic sort: highest score, then most direct lexical hits, then lowest KB ID.
        scored.sort(key=lambda row: (-row[0], -row[1], row[2]))
        top_score = scored[0][0]
        if top_score <= 0.0:
            return []
        relative_floor = round(top_score * effective_ratio, 4)
        remaining_intent_topics = set(query_intent_topics)
        for row in scored:
            if row[3].topic in remaining_intent_topics:
                intent_preserved_ids.add(row[3].id)
                remaining_intent_topics.remove(row[3].topic)
        filtered = [
            row[3]
            for row in scored
            if row[0] >= relative_floor
            or row[3].id in intent_preserved_ids
        ]
        return filtered[:effective_k]


def retrieve_relevant_entries(
    question: str | None,
    *,
    kb_path: str | Path = DEFAULT_KB_PATH,
    top_k: int = DEFAULT_TOP_K,
    min_score: float = DEFAULT_MIN_SCORE,
    min_score_ratio: float = DEFAULT_MIN_SCORE_RATIO,
) -> list[RetrievalMatch]:
    """Load the JSON KB and retrieve up to ``top_k`` relevant entries.

    ``top_k`` is a maximum limit, not a guaranteed count; zero-score entries are
    excluded even when ``min_score=0.0``.

    Args:
        question: Customer question string; empty or non-string inputs return ``[]``.
        kb_path: Path to the JSON knowledge base file.
        top_k: Maximum matches to return (``int >= 0``, not ``bool``).
        min_score: Minimum positive score cutoff (finite number ``>= 0.0``, not ``bool``).
        min_score_ratio: Relative top-score ratio cutoff (finite number in ``[0.0, 1.0]``).

    Raises:
        KnowledgeBaseError: If the KB file is missing, invalid JSON, or malformed.
        TypeError: If ``top_k``, ``min_score``, or ``min_score_ratio`` has an invalid
            type (including ``bool``).
        ValueError: If numeric arguments are negative, ``NaN``, infinite, or out of range.
    """
    retriever = KeywordRetriever.from_json(
        kb_path=kb_path,
        default_top_k=top_k,
        min_score=min_score,
        min_score_ratio=min_score_ratio,
    )
    return retriever.retrieve(question)
