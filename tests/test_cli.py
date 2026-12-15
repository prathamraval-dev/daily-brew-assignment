"""Offline unit tests for the interactive Brew Buddy CLI (Task 5.2)."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from part_b.assistant import (
    NO_MATCH_FALLBACK_ANSWER,
    BrewBuddyAssistant,
    InvalidResponseError,
)
from part_b.cli import CLOSING_MESSAGE, WELCOME_BANNER, main, run_cli
from part_b.providers.base import (
    AuthenticationError,
    BudgetExceededError,
    ConfigurationError,
    LiveCallsDisabledError,
    LLMProvider,
    LLMResult,
    ProviderNetworkError,
    QuotaExhaustedError,
    QuotaStateError,
    RateLimitError,
)
from part_b.providers.config import PricingRatesINR, QuotaLimits
from part_b.providers.gemini import GeminiProvider
from part_b.providers.quota import QuotaTracker
from part_b.retrieval import KeywordRetriever


class ScriptedInput:
    """Deterministic callable feeding scripted lines or exceptions to run_cli."""

    def __init__(self, items: list[str | BaseException]) -> None:
        self._items = iter(items)
        self.prompts: list[str] = []

    def __call__(self, prompt: str = "") -> str:
        self.prompts.append(prompt)
        item = next(self._items)
        if isinstance(item, BaseException):
            raise item
        return item


class MockCLIProvider(LLMProvider):
    """Offline mock LLMProvider returning canned or failing responses per question."""

    provider_name = "gemini"

    def __init__(
        self,
        responses: dict[str, str] | None = None,
        error: Exception | None = None,
    ) -> None:
        super().__init__(model="gemini-3.5-flash-lite")
        self.responses = responses or {}
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, user: str) -> LLMResult:
        self.calls.append((system, user))
        if self.error is not None:
            raise self.error
        text = self.responses.get(user, "Default Brew Buddy answer.")
        return LLMResult(
            provider="gemini",
            model=self.model,
            text=text,
            input_tokens=110,
            output_tokens=20,
            latency_s=0.12,
        )


def test_cli_startup_and_multiple_questions_then_exit():
    provider = MockCLIProvider(
        responses={
            "How do I prepare cold brew at home?": "Steep coarse coffee in cold water at 1:8 for 12-16 hours, then strain.",
            "Does Daily Brew offer free shipping?": "Orders of ₹999 or more get standard free shipping on serviceable pincodes.",
        }
    )
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=provider,
    )
    outputs: list[str] = []
    scripted = ScriptedInput(
        [
            "How do I prepare cold brew at home?",
            "Does Daily Brew offer free shipping?",
            "exit",
        ]
    )

    rc = run_cli(assistant=assistant, input_fn=scripted, output_fn=outputs.append)
    rendered = "\n".join(outputs)

    assert rc == 0
    assert WELCOME_BANNER in rendered
    assert "Customer Question: How do I prepare cold brew at home?" in rendered
    assert "Steep coarse coffee in cold water at 1:8 for 12-16 hours, then strain." in rendered
    assert "Customer Question: Does Daily Brew offer free shipping?" in rendered
    assert "Orders of ₹999 or more get standard free shipping on serviceable pincodes." in rendered
    assert CLOSING_MESSAGE in outputs[-1]
    assert len(provider.calls) == 2

    # Internal prompt rules, KB entry IDs, and raw KB text must not leak to customer output.
    assert "SUPPLIED KNOWLEDGE BASE CONTEXT:" not in rendered
    assert "[kb-002 | topic=" not in rendered
    assert "[kb-017 | topic=" not in rendered


@pytest.mark.parametrize("exit_cmd", ["exit", "quit", "EXIT", "Quit"])
def test_cli_exit_and_quit_commands(exit_cmd: str):
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=MockCLIProvider(),
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput([exit_cmd]),
        output_fn=outputs.append,
    )

    assert rc == 0
    assert CLOSING_MESSAGE in outputs[-1]


def test_cli_handles_empty_input_without_calling_assistant():
    provider = MockCLIProvider(
        responses={"How much caffeine is in instant coffee?": "About 60 mg per cup."}
    )
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=provider,
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput(
            ["", "   ", "How much caffeine is in instant coffee?", "quit"]
        ),
        output_fn=outputs.append,
    )
    rendered = "\n".join(outputs)

    assert rc == 0
    assert rendered.count("Please enter a question") == 2
    assert "About 60 mg per cup." in rendered
    assert len(provider.calls) == 1


@pytest.mark.parametrize("interrupt_exc", [KeyboardInterrupt(), EOFError()])
def test_cli_handles_ctrl_c_and_eof_gracefully(interrupt_exc: BaseException):
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=MockCLIProvider(),
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput([interrupt_exc]),
        output_fn=outputs.append,
    )

    assert rc == 0
    assert CLOSING_MESSAGE in outputs[-1]


def test_cli_displays_no_match_fallback_without_provider_call():
    provider = MockCLIProvider()
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=provider,
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput(["Who won the IPL?", "quit"]),
        output_fn=outputs.append,
    )
    rendered = "\n".join(outputs)

    assert rc == 0
    assert provider.calls == []
    assert "Customer Question: Who won the IPL?" in rendered
    assert f"Brew Buddy: {NO_MATCH_FALLBACK_ANSWER}" in rendered


@pytest.mark.parametrize(
    ("provider_exc", "expected_snippet", "forbidden_snippet"),
    [
        (
            LiveCallsDisabledError("Live API calls disabled", provider="gemini"),
            "Live AI responses are currently disabled",
            "Traceback",
        ),
        (
            AuthenticationError(
                "Bad key AIzaSySecretValue1234567890", provider="gemini", status_code=401
            ),
            "Unable to authenticate with the AI provider",
            "AIzaSySecretValue1234567890",
        ),
        (
            BudgetExceededError("Projected spend ₹199.99 >= ₹200", provider="gemini"),
            "safety budget guard prevents further API usage",
            "199.99",
        ),
        (
            QuotaStateError("Corrupt eval/results/quota_state.json", provider="gemini"),
            "local safety tracker requires operator verification",
            "quota_state.json",
        ),
        (
            RateLimitError("429 limit", provider="gemini", status_code=429),
            "temporarily unavailable due to usage limits",
            "Traceback",
        ),
        (
            QuotaExhaustedError("Daily quota reached", provider="gemini", status_code=429),
            "temporarily unavailable due to usage limits",
            "Traceback",
        ),
        (
            ProviderNetworkError("Connection timeout", provider="gemini"),
            "temporarily unavailable right now",
            "Traceback",
        ),
        (
            ConfigurationError("Missing GEMINI_API_KEY", provider="gemini"),
            "not configured or unavailable",
            "Traceback",
        ),
    ],
)
def test_cli_handles_provider_errors_safely_without_leaking_internals(
    provider_exc: Exception,
    expected_snippet: str,
    forbidden_snippet: str,
):
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=MockCLIProvider(error=provider_exc),
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput(["How do I prepare cold brew at home?", "exit"]),
        output_fn=outputs.append,
    )
    rendered = "\n".join(outputs)

    assert rc == 0
    assert expected_snippet in rendered
    assert forbidden_snippet not in rendered
    assert CLOSING_MESSAGE in outputs[-1]


def test_cli_handles_real_gemini_live_calls_disabled_safeguard(tmp_path: Path):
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
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=gemini,
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput(["How do I prepare cold brew at home?", "exit"]),
        output_fn=outputs.append,
    )
    rendered = "\n".join(outputs)

    assert rc == 0
    assert "Live AI responses are currently disabled" in rendered
    assert "dummy-test-key" not in rendered
    assert CLOSING_MESSAGE in outputs[-1]


def test_cli_handles_invalid_model_response_cleanly():
    class BrokenResponseProvider(LLMProvider):
        provider_name = "gemini"

        def __init__(self) -> None:
            super().__init__(model="gemini-3.5-flash-lite")

        def generate(self, system: str, user: str) -> LLMResult:
            return LLMResult("gemini", self.model, "   ", 10, 0, 0.1)

    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=BrokenResponseProvider(),
    )
    outputs: list[str] = []
    rc = run_cli(
        assistant=assistant,
        input_fn=ScriptedInput(["How do I prepare cold brew at home?", "quit"]),
        output_fn=outputs.append,
    )
    rendered = "\n".join(outputs)

    assert rc == 0
    assert "could not generate a valid response" in rendered


def test_cli_handles_kb_initialization_failure(monkeypatch: pytest.MonkeyPatch):
    def broken_assistant():
        from part_b.retrieval import KnowledgeBaseError

        raise KnowledgeBaseError("Missing kb/knowledge_base.json")

    monkeypatch.setattr("part_b.cli.BrewBuddyAssistant", broken_assistant)
    outputs: list[str] = []
    rc = run_cli(input_fn=ScriptedInput([]), output_fn=outputs.append)
    rendered = "\n".join(outputs)

    assert rc == 1
    assert "could not load the Daily Brew knowledge base" in rendered
    assert "Traceback" not in rendered


def test_python_module_cli_help_runs_cleanly():
    proc = subprocess.run(
        [sys.executable, "-m", "part_b.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "python -m part_b.cli" in proc.stdout


_SENSITIVE_FRAGMENTS = (
    r"C:\Users\Pratham\private\.env",
    "/home/deploy/daily-brew/config.json",
    "AIzaSyFakeKey1234567890",
    "eval/results/quota_state.json",
    "max_budget_inr=199.50",
)
_SENSITIVE_DETAIL = " | ".join(_SENSITIVE_FRAGMENTS)


@pytest.mark.parametrize(
    ("exc_factory", "expected_class", "expected_category", "expected_customer_msg"),
    [
        (
            lambda: AuthenticationError(
                f"Auth failed reading {_SENSITIVE_DETAIL}",
                provider="gemini",
                status_code=401,
            ),
            "AuthenticationError",
            "authentication_error",
            "Unable to authenticate with the AI provider right now.",
        ),
        (
            lambda: QuotaStateError(
                f"Corrupt state at {_SENSITIVE_DETAIL}",
                provider="gemini",
            ),
            "QuotaStateError",
            "quota_state_error",
            "The local safety tracker requires operator verification",
        ),
        (
            lambda: BudgetExceededError(
                f"Budget ceiling hit at {_SENSITIVE_DETAIL}",
                provider="gemini",
            ),
            "BudgetExceededError",
            "budget_exceeded_error",
            "configured safety budget guard prevents further API usage",
        ),
    ],
)
def test_diagnostic_logs_redact_paths_and_secrets_for_provider_errors(
    caplog: pytest.LogCaptureFixture,
    exc_factory,
    expected_class: str,
    expected_category: str,
    expected_customer_msg: str,
):
    assistant = BrewBuddyAssistant(
        retriever=KeywordRetriever.from_json(),
        provider=MockCLIProvider(error=exc_factory()),
    )
    outputs: list[str] = []

    with caplog.at_level(logging.INFO, logger="part_b.cli"):
        rc = run_cli(
            assistant=assistant,
            input_fn=ScriptedInput(["How do I prepare cold brew at home?", "exit"]),
            output_fn=outputs.append,
        )

    rendered = "\n".join(outputs)
    assert rc == 0
    assert expected_customer_msg in rendered
    assert expected_class in caplog.text
    assert expected_category in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in rendered
    assert "Traceback" not in caplog.text


def test_diagnostic_logs_redact_paths_and_secrets_for_assistant_errors(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
):
    class FailingAssistant:
        def answer(self, question: str):
            raise InvalidResponseError(f"Bad model payload: {_SENSITIVE_DETAIL}")

    outputs: list[str] = []
    with caplog.at_level(logging.INFO, logger="part_b.cli"):
        rc = run_cli(
            assistant=FailingAssistant(),
            input_fn=ScriptedInput(["How do I prepare cold brew at home?", "quit"]),
            output_fn=outputs.append,
        )

    rendered = "\n".join(outputs)
    assert rc == 0
    assert "could not generate a valid response" in rendered
    assert "InvalidResponseError" in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in rendered
    assert "Traceback" not in caplog.text


def test_diagnostic_logs_redact_paths_on_kb_init_error(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
):
    def broken_assistant():
        from part_b.retrieval import KnowledgeBaseError

        raise KnowledgeBaseError(f"Missing KB at {_SENSITIVE_DETAIL}")

    monkeypatch.setattr("part_b.cli.BrewBuddyAssistant", broken_assistant)
    outputs: list[str] = []

    with caplog.at_level(logging.INFO, logger="part_b.cli"):
        rc = run_cli(input_fn=ScriptedInput([]), output_fn=outputs.append)

    rendered = "\n".join(outputs)
    assert rc == 1
    assert "could not load the Daily Brew knowledge base" in rendered
    assert "KnowledgeBaseError" in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in rendered
    assert "Traceback" not in caplog.text


def test_diagnostic_logs_redact_paths_and_secrets_for_unexpected_main_error(
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
):
    def crash_cli():
        raise RuntimeError(f"Unhandled crash near {_SENSITIVE_DETAIL}")

    monkeypatch.setattr("part_b.cli.run_cli", crash_cli)

    with caplog.at_level(logging.ERROR, logger="part_b.cli"):
        rc = main([])

    captured = capsys.readouterr()
    assert rc == 1
    assert "Brew Buddy encountered an unexpected error and had to close." in captured.out
    assert "RuntimeError" in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in captured.out
        assert fragment not in captured.err
    assert "Traceback" not in caplog.text
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err


def test_cli_handles_ctrl_c_during_assistant_answer_without_traceback_or_paths(
    caplog: pytest.LogCaptureFixture,
):
    class InterruptingAssistant:
        def answer(self, question: str):
            raise KeyboardInterrupt(f"Interrupted near {_SENSITIVE_DETAIL}")

    outputs: list[str] = []
    with caplog.at_level(logging.INFO, logger="part_b.cli"):
        rc = run_cli(
            assistant=InterruptingAssistant(),
            input_fn=ScriptedInput(["How do I prepare cold brew at home?"]),
            output_fn=outputs.append,
        )

    rendered = "\n".join(outputs)
    assert rc == 0
    assert CLOSING_MESSAGE in outputs[-1]
    assert "KeyboardInterrupt" in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in rendered
    assert "Traceback" not in caplog.text
    assert "Traceback" not in rendered


def test_main_handles_ctrl_c_without_traceback_or_paths(
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
):
    def interrupt_cli():
        raise KeyboardInterrupt(f"Interrupted near {_SENSITIVE_DETAIL}")

    monkeypatch.setattr("part_b.cli.run_cli", interrupt_cli)

    with caplog.at_level(logging.INFO, logger="part_b.cli"):
        rc = main([])

    captured = capsys.readouterr()
    assert rc == 0
    assert CLOSING_MESSAGE in captured.out
    assert "KeyboardInterrupt" in caplog.text
    for fragment in _SENSITIVE_FRAGMENTS:
        assert fragment not in caplog.text
        assert fragment not in captured.out
        assert fragment not in captured.err
    assert "Traceback" not in caplog.text
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err
