"""Interactive terminal interface for the Daily Brew — Brew Buddy assistant."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from part_b.assistant import AssistantError, BrewBuddyAssistant, InvalidResponseError
from part_b.providers.base import (
    AuthenticationError,
    BudgetExceededError,
    ConfigurationError,
    LiveCallsDisabledError,
    ModelUnavailableError,
    ProviderError,
    ProviderNetworkError,
    QuotaExhaustedError,
    QuotaStateError,
    RateLimitError,
)
from part_b.retrieval import KnowledgeBaseError

logger = logging.getLogger(__name__)

EXIT_COMMANDS = frozenset({"exit", "quit"})

WELCOME_BANNER = """============================================================
Welcome to Daily Brew — Brew Buddy Customer Support
============================================================
You can ask about Daily Brew coffee products, brewing methods,
storage tips, current offers, and general order policies.
Type 'exit' or 'quit' (or press Ctrl+C / EOF) to end the chat."""

CLOSING_MESSAGE = (
    "Thank you for chatting with Daily Brew's Brew Buddy. Have a great day!"
)


def _format_provider_error(exc: ProviderError) -> str:
    """Map provider failures to safe, user-friendly messages without leaking internals."""
    if isinstance(exc, LiveCallsDisabledError):
        return (
            "Live AI responses are currently disabled (ALLOW_LIVE_API_CALLS=false). "
            "Enable explicit local opt-in only after verifying your Gemini free-tier "
            "settings, or contact Daily Brew support directly."
        )
    if isinstance(exc, AuthenticationError):
        return (
            "Unable to authenticate with the AI provider right now. "
            "Please verify your local provider configuration or contact support."
        )
    if isinstance(exc, ConfigurationError):
        return (
            "The AI provider is not configured or unavailable right now. "
            "Please check your local provider settings or try again later."
        )
    if isinstance(exc, BudgetExceededError):
        return (
            "This request cannot be completed because the configured safety budget "
            "guard prevents further API usage. Please contact Daily Brew support."
        )
    if isinstance(exc, QuotaStateError):
        return (
            "The local safety tracker requires operator verification before live "
            "requests can continue. Please contact support or an administrator."
        )
    if isinstance(exc, (RateLimitError, QuotaExhaustedError)):
        return (
            "Brew Buddy is temporarily unavailable due to usage limits. "
            "Please wait a moment and try again, or contact Daily Brew support."
        )
    if isinstance(exc, (ModelUnavailableError, ProviderNetworkError, ProviderError)):
        return (
            "The AI service is temporarily unavailable right now. "
            "Please try again shortly or reach out to the Daily Brew support team."
        )
    return "The AI service encountered an error. Please try again shortly."


def run_cli(
    *,
    assistant: BrewBuddyAssistant | Any | None = None,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Run an interactive Brew Buddy chat loop using the configured assistant."""
    output_fn(WELCOME_BANNER)

    if assistant is None:
        try:
            assistant = BrewBuddyAssistant()
        except KnowledgeBaseError as exc:
            logger.info(
                "Knowledge base initialization failed [%s]",
                type(exc).__name__,
            )
            output_fn(
                "\nBrew Buddy could not load the Daily Brew knowledge base right now. "
                "Please contact support or check the local setup."
            )
            output_fn(CLOSING_MESSAGE)
            return 1

    while True:
        try:
            raw_input = input_fn("\nYou: ")
        except (KeyboardInterrupt, EOFError):
            output_fn("")
            output_fn(CLOSING_MESSAGE)
            return 0

        question = raw_input.strip()
        if not question:
            output_fn(
                "Please enter a question, or type 'exit' or 'quit' to leave."
            )
            continue

        if question.lower() in EXIT_COMMANDS:
            output_fn(CLOSING_MESSAGE)
            return 0

        output_fn(f"\nCustomer Question: {question}")
        try:
            response = assistant.answer(question)
        except KeyboardInterrupt as exc:
            logger.info("CLI interrupted during response [%s]", type(exc).__name__)
            output_fn("")
            output_fn(CLOSING_MESSAGE)
            return 0
        except ProviderError as exc:
            logger.info(
                "Provider error [%s category=%s]",
                type(exc).__name__,
                getattr(type(exc), "error_type", "provider_error"),
            )
            output_fn(f"Brew Buddy: {_format_provider_error(exc)}")
            continue
        except (InvalidResponseError, AssistantError, ValueError, TypeError) as exc:
            logger.info(
                "Assistant error [%s]",
                type(exc).__name__,
            )
            output_fn(
                "Brew Buddy: Sorry, I could not generate a valid response for that "
                "question right now. Please try rephrasing or contact Daily Brew support."
            )
            continue

        output_fn(f"Brew Buddy: {response.answer}")


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and start the interactive Brew Buddy session."""
    parser = argparse.ArgumentParser(
        prog="python -m part_b.cli",
        description="Start the interactive Daily Brew — Brew Buddy terminal assistant.",
    )
    parser.parse_args(argv)

    try:
        return run_cli()
    except KeyboardInterrupt as exc:  # pragma: no cover - defensive top-level boundary
        logger.info("CLI interrupted [%s]", type(exc).__name__)
        print("")
        print(CLOSING_MESSAGE)
        return 0
    except Exception as exc:  # pragma: no cover - defensive top-level boundary
        logger.error(
            "Unexpected CLI failure [%s]",
            type(exc).__name__,
        )
        print(
            "Brew Buddy encountered an unexpected error and had to close. "
            "Please try again later."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
