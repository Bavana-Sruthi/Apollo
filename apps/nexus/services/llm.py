"""The only place that talks to Claude."""
from decimal import Decimal
from typing import Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from services.archive import Archive
from services.settings import Settings

T = TypeVar("T", bound=BaseModel)

# USD per million tokens: input, 5-minute cache write, cache read, output.
# https://platform.claude.com/docs/en/about-claude/pricing (December 2026)
SONNET = ("2", "2.5", "0.1", "10")
PRICES = {
    "claude-sonnet-5-6": SONNET,
    "claude-sonnet-5-5": SONNET,
    "claude-sonnet-5": ("2", "2.5", "0.2", "10"),
    "claude-haiku-5-5": ("0.1", "0.125", "0.01", "0.5"),
    "claude-opus-5-6": ("4", "5", "0.2", "20"),
}
UNKNOWN_PRICE = ("10", "12.5", "1", "50")  # Overestimate, so the cap still holds.


class ModelProblem(Exception):
    """A page could not be written. `code` is what the browser shows a message for."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Model(Protocol):
    def ask(self, purpose: str, system: str, prompt: str, shape: type[T]) -> tuple[T, str]:
        """Returns the parsed answer and the name of the model that gave it."""


def cost_of(model: str, usage) -> Decimal:
    price = [Decimal(p) for p in PRICES.get(model, UNKNOWN_PRICE)]
    tokens = (usage.input_tokens, usage.cache_creation_input_tokens or 0,
              usage.cache_read_input_tokens or 0, usage.output_tokens)
    return sum((n * p for n, p in zip(tokens, price)), Decimal(0)) / 1_000_000


class Claude:
    def __init__(self, settings: Settings, archive: Archive):
        self.settings = settings
        self.archive = archive
        # With no key set, the SDK looks for an `ant auth login` profile.
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None)

    def ask(self, purpose: str, system: str, prompt: str, shape: type[T]) -> tuple[T, str]:
        cap = Decimal(str(self.settings.daily_spend_cap_usd))
        if self.archive.spent_today() >= cap:
            raise ModelProblem("spend_cap", f"Today's ${cap} spend cap is used up. It resets at 00:00 UTC.")

        writing = purpose == "weaver"
        # A Sonnet request that is declined is retried server-side on the default
        # fallback model. Haiku has no server-side fallback.
        fallback = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if writing else {}
        try:
            with self.client.beta.messages.stream(
                model=self.settings.weaver_model if writing else self.settings.canon_model,
                max_tokens=32000 if writing else 8000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "medium" if writing else "low",
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(shape)},
                },
                **fallback,
            ) as stream:
                response = stream.get_final_message()
        except anthropic.AuthenticationError as error:
            raise ModelProblem("no_credentials", "The Anthropic API rejected the credentials.") from error
        except anthropic.RateLimitError as error:
            raise ModelProblem("busy", "The Anthropic API is rate limiting requests.") from error
        except anthropic.APIStatusError as error:
            raise ModelProblem("model_error", f"Anthropic API error {error.status_code}: {error.message}") from error
        except anthropic.APIConnectionError as error:
            raise ModelProblem("offline", "Could not reach the Anthropic API.") from error
        except TypeError as error:
            if "authentication method" not in str(error):
                raise
            raise ModelProblem("no_credentials", "No Anthropic credentials are configured.") from error

        # Billed whether or not the answer is usable.
        parts = [p for p in response.usage.iterations or [] if hasattr(p, "input_tokens")] or [response.usage]
        self.archive.record_call(
            purpose, response.model,
            sum(p.input_tokens + (p.cache_creation_input_tokens or 0) + (p.cache_read_input_tokens or 0)
                for p in parts),
            sum(p.output_tokens for p in parts),
            sum((cost_of(getattr(p, "model", None) or response.model, p) for p in parts), Decimal(0)))

        if response.stop_reason != "end_turn":
            raise ModelProblem("model_error", f"The model stopped early ({response.stop_reason}).")
        text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        try:
            return shape.model_validate_json(text), response.model
        except ValidationError as error:
            raise ModelProblem("model_error", "The model's answer was malformed.") from error
