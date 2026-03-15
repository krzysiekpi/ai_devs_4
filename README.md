# AI Devs 4 — rozwiązania zadań kursu

Repozytorium z rozwiązaniami zadań kursu **AI Devs 4**. Kod jest zorganizowany warstwowo — każde kolejne zadanie reużywa istniejących komponentów bez duplikowania kodu.

---

## Struktura projektu

```
ai_devs_4/
├── .env                        # klucze API (nie w repozytorium, patrz .env.example)
├── pyproject.toml              # konfiguracja paczki — pip install -e .
├── ai_devs.py                  # wspólne narzędzia: HTTP, geo, komunikacja z Centralą
│
├── llm/                        # abstrakcja warstwy LLM
│   ├── base.py                 #   interfejs LLMClient + dataklasy ToolCall, LLMResponse
│   ├── openai_client.py        #   implementacja dla OpenAI (domyślnie gpt-4o-mini)
│   └── anthropic_client.py    #   implementacja dla Anthropic (domyślnie claude-haiku-4-5)
│
├── tools/                      # wielokrotnego użytku komponenty agentowe
│   ├── agent.py                #   universalna pętla agenta (ReAct loop)
│   ├── hub_tools.py            #   narzędzia do API kursu: lokalizacje, poziomy dostępu
│   └── submit_tools.py        #   fabryka narzędzia submit_answer
│
└── week1/
    ├── d1_people.py            # D1: filtrowanie CSV + tagowanie zawodów przez LLM
    └── d2_findhim.py           # D2: agent śledczy — znajdź podejrzanego przy elektrowni
```

---

## Instalacja i uruchomienie

### 1. Sklonuj i wejdź do katalogu

```bash
git clone <repo-url>
cd ai_devs_4
```

### 2. Utwórz środowisko wirtualne

```bash
python -m venv .venv
source .venv/bin/activate      # macOS / Linux
# .venv\Scripts\activate       # Windows
```

### 3. Zainstaluj projekt jako paczkę

```bash
pip install -e .
```

Flaga `-e` (editable) oznacza, że zmiany w kodzie są widoczne natychmiast — bez reinstalacji. Dzięki temu możesz pisać `import ai_devs` z dowolnego miejsca w projekcie.

### 4. Skonfiguruj klucze API

Skopiuj plik przykładowy i uzupełnij swoje klucze:

```bash
cp .env.example .env
```

```env
# .env
AIDEVS_API_KEY=twoj_klucz
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...   # opcjonalnie, jeśli używasz Anthropic
```

### 5. Uruchom zadanie

```bash
python -m week1.d1_people
python -m week1.d2_findhim
```

> ⚠️ Uruchamiaj przez `python -m` (jako moduł), nie `python week1/d1_people.py` — inaczej Python nie znajdzie lokalnych importów.

---

## Architektura agenta

Zadania agentowe używają wzorca **ReAct** (Reason + Act):

```
┌─────────────────────────────────────────────────────────┐
│                    Skrypt zadania                        │
│                                                          │
│  1. Przygotuj dane (Python: geo, CSV, filtrowanie)       │
│  2. Zbuduj TOOLS_REGISTRY                                │
│  3. Wywołaj run_agent(client, system_prompt, tools)      │
└──────────────────────────┬──────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│                    tools/agent.py                        │
│                                                          │
│  for iteracja in range(max_iterations):                  │
│    response = client.chat(messages, tools_schemas)       │
│                                                          │
│    if brak tool_calls → zakończ                          │
│                                                          │
│    for tool_call in response.tool_calls:                 │
│      result = tools_registry[name]["handler"](args)  ◄───┼── Python wywołuje narzędzie
│      messages.append(tool_result)                        │
│      if stop_tool i brak błędu → zakończ                 │
└─────────────────────────────────────────────────────────┘
```

**Kluczowa zasada:** matematykę i obliczenia wykonuje Python — LLM dostaje gotowe wyniki i podejmuje decyzje na ich podstawie. Dzięki temu wyniki są zawsze dokładne.

### Narzędzie agenta — format

Każde narzędzie to słownik z dwoma kluczami:

```python
GET_ACCESS_LEVEL = {
    "schema": {                          # 📋 opis dla modelu — kiedy i jak wywołać
        "type": "function",
        "function": {
            "name": "get_access_level",
            "description": "Zwraca poziom dostępu danej osoby.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name":       {"type": "string"},
                    "surname":    {"type": "string"},
                    "birth_year": {"type": "integer"},
                },
                "required": ["name", "surname", "birth_year"],
            },
        },
    },
    "handler": lambda args: _get_access_level(   # ⚡ implementacja — co faktycznie robi
        args["name"], args["surname"], args["birth_year"]
    ),
}
```

Model **nigdy nie wykonuje kodu** — mówi tylko „chcę wywołać to narzędzie z tymi argumentami". Python wywołuje `handler(arguments)` i odsyła wynik.

---

## Zmiana providera LLM

Jedna linia w skrypcie zadania:

```python
# Domyślnie:
from llm.openai_client import OpenAIClient
run_agent(client=OpenAIClient(), ...)

# Zmiana na Anthropic:
from llm.anthropic_client import AnthropicClient
run_agent(client=AnthropicClient(), ...)
```

Reszta kodu — `run_agent`, `hub_tools`, `submit_tools`, `ai_devs` — nie zmienia się wcale. Abstrakcja `LLMClient` ukrywa różnice między API providerów (inne formaty wiadomości, tool results, odpowiedzi asystenta).

---

## Dodawanie nowego zadania

1. Stwórz plik `weekN/dM_nazwa.py`
2. Zaimportuj istniejące narzędzia lub dodaj nowe do `tools/hub_tools.py`
3. Zbuduj `TOOLS_REGISTRY` i wywołaj `run_agent()`
4. Nowe funkcje pomocnicze (HTTP, geo) → `ai_devs.py`

```python
# Minimalny szablon nowego zadania
from llm.openai_client import OpenAIClient
from tools.agent import run_agent
from tools.submit_tools import make_submit_tool

TOOLS_REGISTRY = {
    # ...twoje narzędzia...
    "submit_answer": make_submit_tool(
        task="nazwa_zadania",
        answer_properties={"answer": {"type": "string"}},
        required=["answer"],
        answer_mapper=lambda args: {"answer": args["answer"]},
    ),
}

def main():
    run_agent(
        client=OpenAIClient(),
        system_prompt="Opis zadania dla agenta...",
        tools_registry=TOOLS_REGISTRY,
    )

if __name__ == "__main__":
    main()
```

---

## Zadania

| Tydzień | Dzień | Plik | Opis |
|---------|-------|------|------|
| 1 | D1 | `week1/d1_people.py` | Filtrowanie bazy osób + tagowanie zawodów przez LLM (structured output) |
| 1 | D2 | `week1/d2_findhim.py` | Agent śledczy: identyfikacja podejrzanego przy elektrowni jądrowej |
