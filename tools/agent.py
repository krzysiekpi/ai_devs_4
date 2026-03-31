"""
Wspólna pętla agenta — używana przez wszystkie zadania kursu.

Użycie w skrypcie zadania:
    from tools.agent import run_agent
    from llm.openai_client import OpenAIClient

    run_agent(
        client=OpenAIClient(),
        system_prompt="...",
        tools_registry=TOOLS_REGISTRY,
    )

Zmiana providera LLM = zmiana jednej linii:
    client=AnthropicClient()
"""
import json
import logging

from llm.base import LLMClient

log = logging.getLogger(__name__)

MAX_ITERATIONS = 20


def run_agent(
    client: LLMClient,
    system_prompt: str,
    tools_registry: dict,            # {"fn_name": {"schema": ..., "handler": ...}}
    max_iterations: int = MAX_ITERATIONS,
    stop_tool: str = "submit_answer",  # nazwa narzędzia kończącego pracę agenta
) -> dict | None:
    """
    Uruchamia pętlę agenta i zwraca wynik ostatniego wywołania stop_tool.

    Pętla:
    1. Wyślij messages do LLM
    2. Jeśli model nie chce wywołać narzędzia → zakończ
    3. Dla każdego tool_call: wywołaj handler, dodaj wynik do historii
    4. Jeśli wywołano stop_tool bez błędu → zakończ
    5. Powtarzaj do max_iterations
    """
    tools_schemas = [t["schema"] for t in tools_registry.values()]
    messages = [{"role": "system", "content": system_prompt}]

    log.info("Agent startuje...")

    for i in range(max_iterations):
        response = client.chat(messages=messages, tools=tools_schemas)

        # Model odpowiedział tekstem — nie chce wywoływać narzędzi
        if not response.tool_calls:
            log.warning("Agent zakończył bez %s:\n%s", stop_tool, response.content)
            return None

        # Dodaj odpowiedź asystenta do historii (w formacie danego providera)
        messages.append(client.assistant_message(response.raw))

        for tool_call in response.tool_calls:
            log.info("[%d] Agent wywołuje: %s(%s)", i + 1, tool_call.name, tool_call.arguments)

            # Guard: model mógł "zahallucynować" nazwę narzędzia — zamiast KeyError
            # zwracamy błąd do modelu, który może się poprawić w następnej iteracji.
            if tool_call.name not in tools_registry:
                error_msg = (
                    f"Nieznane narzędzie: '{tool_call.name}'. "
                    f"Dostępne: {list(tools_registry.keys())}"
                )
                log.warning("[UWAGA] %s", error_msg)
                messages.append(
                    client.tool_result_message(
                        tool_call.id,
                        json.dumps({"error": error_msg}, ensure_ascii=False),
                    )
                )
                continue

            handler = tools_registry[tool_call.name]["handler"]
            try:
                result = handler(tool_call.arguments)
            except Exception as exc:
                # Handler rzucił wyjątek — zamiast crashować agenta, zwracamy
                # błąd do LLM, który może spróbować innego podejścia
                log.warning("[%d] Handler %s rzucił wyjątek: %s", i + 1, tool_call.name, exc)
                result = {"error": f"Handler error: {exc}"}

            log.debug("Wynik: %s", result)

            # Dodaj wynik narzędzia do historii
            messages.append(
                client.tool_result_message(
                    tool_call_id=tool_call.id,
                    result=json.dumps(result, ensure_ascii=False),
                )
            )

            # stop_tool bez błędu = sukces, kończymy
            if tool_call.name == stop_tool and "error" not in result:
                log.info("Agent zakończył zadanie.")
                return result

    log.warning("Osiągnięto limit %d iteracji.", max_iterations)
    return None
