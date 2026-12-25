"""Optional: writes pages with Claude instead of a local model. Every call costs money."""
from collections.abc import Iterator
from decimal import Decimal

import anthropic

from services.llm import ModelProblem, Reply, Request
from services.settings import Settings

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


def cost_of(model: str, usage) -> Decimal:
    price = [Decimal(p) for p in PRICES.get(model, UNKNOWN_PRICE)]
    tokens = (usage.input_tokens, usage.cache_creation_input_tokens or 0,
              usage.cache_read_input_tokens or 0, usage.output_tokens)
    return sum((n * p for n, p in zip(tokens, price)), Decimal(0)) / 1_000_000


class Claude:
    paid = True
    max_prompt_chars = None

    def __init__(self, settings: Settings):
        self.models = {"weaver": settings.weaver_model, "genesis": settings.weaver_model, "oracle": settings.weaver_model, "echo": settings.weaver_model, "chronos": settings.weaver_model, "anomaly": settings.weaver_model,
                       "canon": settings.canon_model}
        for name in self.models.values():
            if not name.startswith("claude-"):
                raise RuntimeError(f"MODEL_PROVIDER=anthropic cannot run {name}. Set WEAVER_MODEL and CANON_MODEL.")
        # With no key set, the SDK looks for an `ant auth login` profile.
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None)

    def status(self) -> dict:
        return {"provider": "anthropic", "models": self.models, "state": "ready"}

    def stream(self, request: Request) -> Iterator[str | Reply]:
        writing = request.purpose != "canon"
        # A Sonnet request that is declined is retried server-side on the default
        # fallback model. Haiku has no server-side fallback.
        fallback = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if writing else {}
        try:
            with self.client.beta.messages.stream(
                model=self.models[request.purpose],
                max_tokens=32000 if writing else 8000,
                system=[{"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": request.prompt}],
                output_config={
                    "effort": "medium" if writing else "low",
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(request.shape)},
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

        # After a fallback only the last text block is the answer, so it is not passed on in pieces.
        yield next((b.text for b in reversed(response.content) if b.type == "text"), "")
        parts = [p for p in response.usage.iterations or [] if hasattr(p, "input_tokens")] or [response.usage]
        yield Reply(
            response.model,
            sum(p.input_tokens + (p.cache_creation_input_tokens or 0) + (p.cache_read_input_tokens or 0)
                for p in parts),
            sum(p.output_tokens for p in parts),
            sum((cost_of(getattr(p, "model", None) or response.model, p) for p in parts), Decimal(0)),
            None if response.stop_reason == "end_turn" else
            ModelProblem("model_error", f"The model stopped early ({response.stop_reason})."))
