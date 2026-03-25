"""
Implementacja LLMClient dla Anthropic (Claude).

Główne różnice vs OpenAI:
- system prompt jest osobnym parametrem, nie częścią messages
- tool_calls są w blokach content (nie osobnym polem)
- wynik narzędzia ma role="user" z type="tool_result" (nie role="tool")
- narzędzia mają format "input_schema" zamiast "parameters"
- system prompt owijany w cache_control dla prompt cachingu (oszczędność 50-90% kosztu inputu)
"""
import json
import logging
import os

import anthropic

from llm.base import LLMClient, LLMResponse, ToolCall

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-4-5"


def _openai_tool_to_anthropic(tool: dict) -> dict:
    """Konwertuje schemat narzędzia z formatu OpenAI na format Anthropic."""
    fn = tool["function"]
    return {
        "name": fn["name"],
        "description": fn.get("description", ""),
        "input_schema": fn["parameters"],
    }


def _split_system(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """Wydziela system prompt z listy wiadomości (Anthropic wymaga go osobno)."""
    system = None
    rest = []
    for m in messages:
        if m["role"] == "system":
            system = m["content"]
        else:
            rest.append(m)
    return system, rest


class AnthropicClient(LLMClient):
    def __init__(self, model: str = DEFAULT_MODEL, api_key: str | None = None):
        self.model = model
        self._client = anthropic.Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY", ""))

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model: str | None = None,
    ) -> LLMResponse:
        system, msgs = _split_system(messages)

        kwargs = {
            "model": model or self.model,
            "max_tokens": 4096,
            "messages": msgs,
        }
        if system:
            # cache_control: ephemeral — Anthropic cache'uje prompt na 5 min.
            # Przy wielokrotnych wywołaniach z tym samym system promptem oszczędza
            # 50-90% kosztów tokenów wejściowych (wymaga min. 1024 tokenów).
            kwargs["system"] = [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ]
        if tools:
            kwargs["tools"] = [_openai_tool_to_anthropic(t) for t in tools]

        response = self._client.messages.create(**kwargs)

        usage = response.usage
        log.info(
            f"[Anthropic] tokens — input: {usage.input_tokens}, "
            f"output: {usage.output_tokens}, "
            f"cached_input: {getattr(usage, 'cache_read_input_tokens', 0)}, "
            f"cache_write: {getattr(usage, 'cache_creation_input_tokens', 0)}"
        )

        tool_calls = []
        text_content = None

        for block in response.content:
            if block.type == "tool_use":
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input,
                ))
            elif block.type == "text":
                text_content = block.text

        return LLMResponse(
            content=text_content,
            tool_calls=tool_calls,
            raw=response,
        )

    def tool_result_message(self, tool_call_id: str, result: str) -> dict:
        # Anthropic: wynik narzędzia to wiadomość "user" z blokiem tool_result
        return {
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": tool_call_id,
                "content": result,
            }],
        }

    def assistant_message(self, raw_response: object) -> dict:
        # Anthropic: wiadomość asystenta to lista bloków content z oryginalnej odpowiedzi
        return {
            "role": "assistant",
            "content": raw_response.content,
        }
