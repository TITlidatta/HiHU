"""The single door to the model: checks readiness and budget, hides personal data,
records token usage and cost."""

import json
from datetime import UTC, datetime

from sqlalchemy import func, select

from assistant.core.errors import AppError, LLMUnavailable
from assistant.database.models import LLMUsage
from assistant.llm.types import LLMResponse
from assistant.security.pii import Pseudonymizer

# USD per million tokens: (input, output)
PRICES = {
    "claude-opus-5-5": (15.0, 75.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-haiku-5-5": (1.0, 5.0),
}


class LLMGateway:
    def __init__(self, settings, db, provider=None):
        self.settings = settings
        self.db = db
        self.provider = provider

    def _provider(self):
        if self.provider is None:
            if not self.settings.anthropic_api_key:
                raise LLMUnavailable("No ANTHROPIC_API_KEY configured")
            from assistant.llm.providers import AnthropicProvider

            self.provider = AnthropicProvider(self.settings.anthropic_api_key)
        return self.provider

    def month_spend(self) -> float:
        start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        with self.db.session() as s:
            return s.scalar(select(func.coalesce(func.sum(LLMUsage.cost_usd), 0.0)).where(LLMUsage.at >= start))

    def check_ready(self) -> None:
        self._provider()
        if self.month_spend() >= self.settings.monthly_budget_usd:
            raise AppError("Monthly LLM budget used up", code="budget_exceeded")

    def complete(self, system: str, messages: list, tools: list | None = None, *, purpose: str = "chat",
                 model: str | None = None, pseudo: Pseudonymizer | None = None) -> LLMResponse:
        self.check_ready()
        pseudo = pseudo or Pseudonymizer()
        model = model or self.settings.model
        resp = self._provider().complete(model=model, system=pseudo.mask(system), messages=pseudo.mask(messages),
                                         tools=tools or [], max_tokens=self.settings.max_tokens)
        resp.text = pseudo.unmask(resp.text)
        for call in resp.tool_calls:
            call.input = pseudo.unmask(call.input)
        price_in, price_out = PRICES.get(resp.model or model, (3.0, 15.0))
        resp.cost_usd = (resp.input_tokens * price_in + resp.output_tokens * price_out) / 1_000_000
        with self.db.session() as s:
            s.add(LLMUsage(model=resp.model or model, purpose=purpose, input_tokens=resp.input_tokens,
                           output_tokens=resp.output_tokens, cost_usd=resp.cost_usd))
        return resp

    def complete_json(self, system: str, prompt: str, purpose: str) -> dict:
        """Ask for a JSON object and parse it (used by the meeting/email/presentation helpers)."""
        resp = self.complete(system + "\nAnswer with one JSON object only.",
                             [{"role": "user", "content": prompt}], purpose=purpose)
        text = resp.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise AppError("The model did not return valid JSON", code="bad_model_output") from exc

    def usage(self) -> dict:
        with self.db.session() as s:
            rows = s.execute(select(LLMUsage.model, func.count(), func.sum(LLMUsage.cost_usd))
                             .group_by(LLMUsage.model)).all()
        return {"month_spend_usd": round(self.month_spend(), 6),
                "by_model": [{"model": m, "calls": n, "cost_usd": round(c or 0, 6)} for m, n, c in rows]}
