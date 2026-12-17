"""Model providers. AnthropicProvider is real; FakeProvider replays scripted answers in tests."""

from collections.abc import Callable
from typing import Any

from assistant.llm.types import LLMResponse, ToolCall


class AnthropicProvider:
    def __init__(self, api_key: str):
        import anthropic  # imported here so tests never need the real SDK client

        self.client = anthropic.Anthropic(api_key=api_key)

    def complete(self, *, model: str, system: str, messages: list, tools: list, max_tokens: int) -> LLMResponse:
        kwargs: dict[str, Any] = {"model": model, "system": system, "messages": messages, "max_tokens": max_tokens}
        if tools:
            kwargs["tools"] = tools
        msg = self.client.messages.create(**kwargs)
        text = "".join(b.text for b in msg.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in msg.content if b.type == "tool_use"]
        return LLMResponse(text=text, tool_calls=calls, stop_reason=msg.stop_reason or "end_turn", model=msg.model,
                           input_tokens=msg.usage.input_tokens, output_tokens=msg.usage.output_tokens)


class FakeProvider:
    """Returns the given responses in order. A response may also be a function of the request."""

    def __init__(self, responses: list[LLMResponse | str | Callable[[dict], LLMResponse]] | None = None):
        self.responses = list(responses or [])
        self.requests: list[dict] = []

    def complete(self, **request) -> LLMResponse:
        self.requests.append(request)
        if not self.responses:
            return LLMResponse(text="(no scripted reply)", model=request["model"])
        item = self.responses.pop(0)
        if callable(item):
            item = item(request)
        if isinstance(item, str):
            item = LLMResponse(text=item)
        item.model = item.model or request["model"]
        return item
