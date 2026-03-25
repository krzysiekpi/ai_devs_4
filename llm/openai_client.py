"""
Implementacja LLMClient dla OpenAI.
"""
import json
import logging
import os

from openai import OpenAI

from llm.base import LLMClient, LLMResponse, ToolCall

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-4o-mini"


class OpenAIClient(LLMClient):
    def __init__(self, model: str = DEFAULT_MODEL, api_key: str | None = None):
        self.model = model
        self._client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY", ""))

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model: str | None = None,
        response_format: dict | None = None,
    ) -> LLMResponse:
        kwargs = {
            "model": model or self.model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        if response_format:
            kwargs["response_format"] = response_format

        response = self._client.chat.completions.create(**kwargs)

        usage = response.usage
        cached = 0
        if hasattr(usage, "prompt_tokens_details") and usage.prompt_tokens_details:
            cached = getattr(usage.prompt_tokens_details, "cached_tokens", 0) or 0
        log.info(
            f"[OpenAI] tokens — prompt: {usage.prompt_tokens}, "
            f"completion: {usage.completion_tokens}, cached: {cached}"
        )

        msg = response.choices[0].message

        tool_calls = []
        if msg.tool_calls:
            tool_calls = [
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=json.loads(tc.function.arguments),
                )
                for tc in msg.tool_calls
            ]

        return LLMResponse(
            content=msg.content,
            tool_calls=tool_calls,
            raw=msg,
        )

    def tool_result_message(self, tool_call_id: str, result: str) -> dict:
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": result,
        }

    def assistant_message(self, raw_response: object) -> dict:
        """Konwertuje ChatCompletionMessage SDK object na plain dict (wire format OpenAI)."""
        msg = raw_response
        result: dict = {"role": msg.role, "content": msg.content}
        if msg.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,  # już JSON string — nie rób json.dumps()
                    },
                }
                for tc in msg.tool_calls
            ]
        return result
