"""
Abstrakcja klienta LLM.

Każdy provider (OpenAI, Anthropic...) implementuje LLMClient.
Reszta kodu używa tylko tego interfejsu — nigdy bezpośrednio openai.OpenAI ani anthropic.Anthropic.

Dzięki temu zmiana providera = zmiana jednej linii w skrypcie zadania:
    client = OpenAIClient()       # teraz
    client = AnthropicClient()    # po zmianie
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    """Pojedyncze wywołanie narzędzia zwrócone przez model."""
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResponse:
    """Ujednolicona odpowiedź z modelu."""
    content: str | None          # tekst jeśli model odpowiedział tekstem
    tool_calls: list[ToolCall]   # lista wywołań narzędzi (może być pusta)
    raw: object = field(repr=False)  # oryginalna odpowiedź z SDK (do debugowania)


class LLMClient(ABC):
    """Interfejs wspólny dla wszystkich providerów LLM."""

    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model: str | None = None,
    ) -> LLMResponse:
        """
        Wysyła wiadomości do modelu i zwraca ujednoliconą odpowiedź.

        Args:
            messages: historia w formacie OpenAI [{role, content}, ...]
            tools:    lista schematów narzędzi w formacie OpenAI
            model:    nadpisuje domyślny model klienta
        """
        ...

    @abstractmethod
    def tool_result_message(self, tool_call_id: str, result: str) -> dict:
        """
        Buduje wiadomość z wynikiem narzędzia w formacie danego providera.
        OpenAI i Anthropic mają różne formaty tej wiadomości.
        """
        ...

    @abstractmethod
    def assistant_message(self, raw_response: object) -> dict:
        """
        Buduje wiadomość asystenta do dodania do historii.
        Musi zawierać informacje o tool_calls żeby provider mógł je sparować z wynikami.
        """
        ...
