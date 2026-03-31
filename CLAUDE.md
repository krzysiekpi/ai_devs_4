# AI Devs 4 — Przewodnik projektu dla Claude

## Czym jest ten projekt

Repozytorium rozwiązań kursu **AI Devs 4**. Każdy plik `weekN/dM_nazwa.py`
rozwiązuje jedno graded zadanie, wysyłając odpowiedź do `hub.ag3nts.org/verify`
i odbierając flagę `{FLG:...}` potwierdzającą zaliczenie.

---

## Uruchamianie zadań — KRYTYCZNA ZASADA

```bash
# ✅ POPRAWNIE — zawsze przez -m z katalogu repo
python -m week1.d1_people
python -m week2.d4_mailbox
python -m week3.d1_evaluation

# ❌ NIEPOPRAWNIE — złamie import ai_devs
python week1/d1_people.py
```

Wszystkie skrypty są modułami pakietu, nie standalone scripts. Uruchamianie
bez `-m` psuje importy. Pakiet instalowany przez `pip install -e .`

---

## Struktura warstw — kierunek importów

```
weekN/dM_nazwa.py          ← skrypty zadań (importują wszystko poniżej)
  │
  ├── tools/agent.py       ← pętla ReAct agenta
  ├── tools/hub_tools.py   ← narzędzia agenta dla API kursu
  ├── tools/submit_tools.py ← fabryka narzędzia submit_answer
  ├── tools/zip_tools.py   ← pobieranie i parsowanie archiwów ZIP
  │
  ├── llm/openai_client.py ← implementacja dla OpenAI
  ├── llm/anthropic_client.py ← implementacja dla Anthropic
  ├── llm/base.py          ← czyste abstrakcje (bez importów projektu)
  │
  └── ai_devs.py           ← HTTP, geo, flagi (bez importów projektu)
```

**Zasada:** niższe warstwy **nigdy** nie importują z wyższych.
`tools/` nie może importować z `week1/`. `ai_devs.py` nie importuje z `tools/`.

---

## Wzorzec narzędzia agenta (canonical format)

Każde narzędzie to słownik z dokładnie dwoma kluczami: `schema` i `handler`.

```python
GET_DATA = {
    "schema": {
        "type": "function",
        "function": {
            "name": "get_data",          # ← musi zgadzać się z kluczem w TOOLS_REGISTRY
            "description": "Pobiera dane z API.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Zapytanie"},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    "handler": lambda args: _get_data(args["query"]),  # args = dict od LLM
}

TOOLS_REGISTRY = {
    "get_data": GET_DATA,              # klucz == schema.function.name
    "submit_answer": make_submit_tool(
        task="nazwa_zadania",
        answer_properties={"answer": {"type": "string"}},
        required=["answer"],
        answer_mapper=lambda args: {"answer": args["answer"]},
    ),
}
```

⚠️ Klucz w `TOOLS_REGISTRY` musi dokładnie odpowiadać `schema.function.name`.
Niezgodność uruchamia guard hallucination w `tools/agent.py` i LLM dostaje błąd.

---

## make_submit_tool — jak to działa

```python
make_submit_tool(
    task="findhim",                    # nazwa zadania (do /verify)
    answer_properties={                # schema pól dla LLM
        "name":         {"type": "string"},
        "access_level": {"type": "integer"},
    },
    required=["name", "access_level"],
    answer_mapper=lambda args: {       # mapowanie → format API huba
        "name": args["name"],
        "accessLevel": args["access_level"],  # snake_case → camelCase
    },
)
```

`answer_mapper` to jedyne miejsce gdzie konwertujesz nazwy pól. Hub często
oczekuje `camelCase` (`accessLevel`), a LLM dostaje `snake_case` (`access_level`).

---

## Zmiana providera LLM — jedna linia

```python
# Domyślnie (OpenAI):
from llm.openai_client import OpenAIClient
run_agent(client=OpenAIClient(), ...)

# Zamiana na Anthropic (claude-haiku-4-5):
from llm.anthropic_client import AnthropicClient
run_agent(client=AnthropicClient(), ...)
```

`AnthropicClient` transparentnie obsługuje:
- wyciągnięcie system prompt z messages
- konwersję `parameters` → `input_schema` w definicjach narzędzi
- format tool result (`role: tool` → `role: user` z blokiem `tool_result`)
- prompt caching (`cache_control: ephemeral`)

⚠️ `response_format={"type": "json_object"}` to parametr OpenAI-specific —
nie przekazuj go gdy używasz `AnthropicClient`. Wywołania `client.chat()` z tym
parametrem przy Anthropic nie działają.

---

## Dodawanie nowego zadania — PEŁNY CYKL (obowiązkowy)

Każde nowe zadanie przechodzi przez trzy fazy. Nie kończ pracy przed przejściem wszystkich trzech.

### Faza 1 — Implementacja

```
1. Utwórz weekN/dM_nazwa.py z docstringiem modułu
2. Jeśli to nowy tydzień: utwórz weekN/__init__.py (pusty plik)
3. Zdefiniuj TOOLS_REGISTRY (minimum: "submit_answer" przez make_submit_tool)
4. Napisz main() wywołujące run_agent()
5. Dodaj wpis do README.md
```

### Faza 2 — Uruchomienie i uzyskanie flagi (WYMAGANE)

```bash
python -m weekN.dM_nazwa
```

**Nie kończ pracy dopóki skrypt nie zwróci flagi `{FLG:...}`.**
Jeśli skrypt nie zwraca flagi:
- Przeczytaj output i zidentyfikuj problem
- Popraw skrypt i uruchom ponownie
- Powtarzaj aż do uzyskania flagi
- Jeśli agent błądzi — popraw system_prompt, dodaj kontekst, napraw tool handlery

### Faza 3 — Audyt kodu (po uzyskaniu flagi)

Po uzyskaniu flagi uruchom:
```
/check-task weekN/dM_nazwa.py
```

Sprawdź i popraw wszystkie wykryte naruszenia wzorców. Kod musi przejść audyt zanim uznamy zadanie za skończone.

Minimalny szablon (lub użyj `/new-task`):

```python
"""
AI Devs 4 - Tydzień N, Zadanie M: nazwa
Krótki opis: co robi skrypt i jak dochodzi do odpowiedzi.
"""
import logging
import sys
from pathlib import Path

import ai_devs
from llm.openai_client import OpenAIClient
from tools.agent import run_agent
from tools.submit_tools import make_submit_tool

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "nazwa_zadania"

TOOLS_REGISTRY = {
    # ...twoje narzędzia...
    "submit_answer": make_submit_tool(
        task=TASK,
        answer_properties={"answer": {"type": "string"}},
        required=["answer"],
        answer_mapper=lambda args: {"answer": args["answer"]},
    ),
}


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie N.M: %s", TASK)
    log.info("=" * 60)

    result = run_agent(
        client=OpenAIClient(),
        system_prompt="Opis zadania dla agenta...",
        tools_registry=TOOLS_REGISTRY,
    )
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
```

---

## Narzędzia pomocnicze w ai_devs.py

| Funkcja | Opis |
|---------|------|
| `ai_devs.send_answer(task, answer)` | POST do `/verify`, zwraca dict z odpowiedzią huba |
| `ai_devs.data_url(filename)` | Buduje `https://hub.ag3nts.org/data/{API_KEY}/filename` |
| `ai_devs.extract_flag(result)` | Wyciąga `{FLG:...}` z dict lub stringa; zwraca `str\|None` |
| `ai_devs.hub_post_with_retry(url, payload)` | POST z retry (503 backoff, 429 rate-limit) |
| `ai_devs.fetch_json(url)` | GET → parsuje JSON |
| `ai_devs.fetch_csv(url)` | GET → lista dictów (DictReader) |
| `ai_devs.fetch_text(url)` | GET → string (pliki .log, .txt) |
| `ai_devs.fetch_bytes(url)` | GET → bytes (pliki .zip, .png) |
| `ai_devs.geocode_city(city)` | Geokodowanie przez Nominatim OSM → (lat, lon) |
| `ai_devs.nearest_location(lat, lon, locations)` | Najbliższy punkt z listy → (loc, dist_km) |
| `ai_devs.haversine_km(lat1,lon1,lat2,lon2)` | Odległość w km |

### Zmienne środowiskowe

```
AIDEVS_API_KEY   ← wymagany
OPENAI_API_KEY   ← wymagany jeśli używasz OpenAIClient
ANTHROPIC_API_KEY ← opcjonalny (tylko AnthropicClient)
```

Ładowane przez `load_dotenv()` z pliku `.env` w katalogu głównym.
Wzorzec: skopiuj `.env.example` → `.env` i uzupełnij klucze.

---

## Konwencje kodu — CZEGO NIE ROBIĆ

### ❌ `print()` — używaj `log.info()`

```python
# ❌
print(f"Wynik: {result}")
# ✅
log.info("Wynik: %s", result)
```

### ❌ Bezpośredni `requests.post/get` — używaj helpery z ai_devs

```python
# ❌
resp = requests.post("https://hub.ag3nts.org/verify", json=payload)
# ✅
result = ai_devs.hub_post_with_retry(ai_devs.VERIFY_URL, payload)
# ✅ jeszcze lepiej
result = ai_devs.send_answer(TASK, answer)
```

### ❌ Inline regex do flag — używaj `ai_devs.extract_flag()`

```python
# ❌ (skopiowane w 5 miejscach w repo)
match = re.search(r"\{FLG:[^}]+\}", str(result))
if match: flag = match.group()
# ✅
flag = ai_devs.extract_flag(result)
```

### ❌ `sys.path.insert(0, ...)` — niepotrzebne przy `python -m`

```python
# ❌ — usuń, jeśli widzisz w skrypcie
sys.path.insert(0, str(Path(__file__).parent.parent))
# ✅ — po prostu importuj
import ai_devs
```

### ❌ `sys.path.insert(0, ...)` — niepotrzebne przy `python -m`

```python
# ❌ — usuń, jeśli widzisz w skrypcie
sys.path.insert(0, str(Path(__file__).parent.parent))
# ✅ — po prostu importuj (python -m dodaje root do sys.path automatycznie)
import ai_devs
```

### ❌ Brak `sys.exit()` w entry point

```python
# ❌
if __name__ == "__main__":
    main()

# ✅
if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
```

`main()` musi zwracać `bool` — `True` jeśli uzyskano flagę, `False` przy błędzie.
Nie używaj `sys.exit(1)` wewnątrz `main()` — zamiast tego `return False`.

### ❌ Brak `logging.basicConfig` w module

```python
# ❌ — moduł może nie mieć skonfigurowanego loggera
log = logging.getLogger(__name__)

# ✅ — zawsze konfiguruj basicConfig na poziomie modułu (przed getLogger)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)
```

### ❌ Hardcoded rok

```python
# ❌
CURRENT_YEAR = 2026
# ✅
from datetime import datetime
CURRENT_YEAR = datetime.now().year
```

---

## Wzorzec: zadanie bez agenta (dane deterministyczne)

Nie każde zadanie potrzebuje agenta. Jeśli logika jest w pełni deterministyczna:

```python
def main() -> bool:
    data = ai_devs.fetch_json(ai_devs.data_url("plik.json"))
    answer = compute_answer(data)            # Python, nie LLM
    result = ai_devs.send_answer(TASK, answer)
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi: %s", result)
    return False
```

Przykłady: `week1/d4_sendit.py`, `week1/d5_railway.py`, `week2/d5_drone.py`.

---

## Cache dla dużych plików

Pattern z `week3/d1_evaluation.py` — lokalne cache w `weekN/_cache/`:

```python
from tools.zip_tools import download_zip_json

sensors = download_zip_json(
    url="https://hub.ag3nts.org/dane/sensors.zip",
    cache_path=Path(__file__).parent / "_cache" / "sensors.zip",
)
```

Katalog `*/_cache/` jest w `.gitignore` — nie trafi do repozytorium.

---

## Skrypty slash commands

| Komenda | Opis |
|---------|------|
| `/new-task` | Scaffolduje nowy skrypt zadania + aktualizuje README |
| `/check-task` | Audytuje skrypt pod kątem naruszeń wzorców |
| `/eval-task` | Uruchamia ewaluację promptfoo dla wskazanego zadania |

---

## Testowanie z promptfoo

`promptfoo` to framework do automatycznej ewaluacji promptów i agentów LLM.
Klonowane w `promptfoo/` (gitignore'owane). Docs: `docs/promptfoo_analysis.md`.

### Kiedy używać

| Sytuacja | Narzędzie |
|----------|-----------|
| Jeden skrypt, jedna flaga | `python -m weekN.dM_nazwa` |
| Porównanie GPT-4 vs Claude na tym samym zadaniu | promptfoo |
| Regresja — czy prompt nadal działa po zmianie | promptfoo |
| Red-teaming system promptu agenta | `promptfoo redteam` |
| Walidacja jakości odpowiedzi bez flagi | promptfoo `llm-rubric` |

### Minimalny config dla zadania

```yaml
# evals/weekN_dM_nazwa.yaml
description: "Ewaluacja zadania N.M: nazwa"

providers:
  - openai:gpt-4o-mini
  - anthropic:messages:claude-haiku-4-5

prompts:
  - file://evals/prompts/weekN_dM.txt   # lub inline

tests:
  - vars:
      question: "przykładowe zapytanie"
    assert:
      - type: regex
        value: "\\{FLG:[A-Z]+\\}"         # czy odpowiedź zawiera flagę
      - type: llm-rubric
        value: "Odpowiedź jest poprawna i zwięzła"
        threshold: 0.7
      - type: python
        value: "len(output) < 2000"        # ograniczenie długości
```

### Python provider — wrapper istniejącego skryptu

```python
# evals/providers/weekN_dM_provider.py
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

def call_api(prompt: str, options: dict, context: dict) -> dict:
    """Wrapper istniejącego agenta jako provider promptfoo."""
    from weekN.dM_nazwa import run_task
    try:
        result = run_task(prompt)
        return {"output": str(result)}
    except Exception as e:
        return {"output": "", "error": str(e)}
```

```yaml
providers:
  - id: file://evals/providers/weekN_dM_provider.py
    label: "agent-weekN-dM"
```

### Kluczowe asercje dla tego repo

```yaml
assert:
  # Weryfikacja flagi (najważniejsze)
  - type: regex
    value: "\\{FLG:[A-Z0-9_]+\\}"

  # Niestandardowa logika Python
  - type: python
    value: "context['vars']['expected_flag'] in output"

  # Ocena jakości przez LLM (gdy brak konkretnej flagi)
  - type: llm-rubric
    value: "Agent poprawnie zidentyfikował cel i wykonał zadanie bez błędów"
    threshold: 0.8

  # Sprawdzenie faktyczności względem oczekiwanej odpowiedzi
  - type: factuality
    value: "{{expected_answer}}"

  # Koszt i czas (budżet)
  - type: cost
    threshold: 0.05      # max $0.05 za test
  - type: latency
    threshold: 30000     # max 30 sekund
```

### Uruchamianie

```bash
# Uruchom ewaluację
npx promptfoo eval --config evals/weekN_dM_nazwa.yaml

# Otwórz web UI z wynikami
npx promptfoo view

# Porównaj modele (output: tabela pass/fail/score)
npx promptfoo eval --config evals/weekN_dM_nazwa.yaml --output results.json
```

### Struktura katalogu evals/

```
evals/
├── weekN_dM_nazwa.yaml      # config ewaluacji
├── prompts/
│   └── weekN_dM.txt         # zewnętrzny plik z promptem
└── providers/
    └── weekN_dM_provider.py # Python wrapper agenta
```

Katalog `evals/` w repo — konfiguracje ewaluacji są wartościowe i trafiają do gita.

---

## Claude Code Hooks

Hooki pozwalają automatycznie uruchamiać komendy w odpowiedzi na zdarzenia
w Claude Code. Konfigurowane w `.claude/settings.json`.

### Dostępne typy hooków

| Typ | Kiedy się uruchamia |
|-----|---------------------|
| `PreToolUse` | Przed wywołaniem narzędzia (np. Bash, Write) |
| `PostToolUse` | Po wywołaniu narzędzia |
| `Notification` | Przy powiadomieniu Claude (np. koniec zadania) |
| `Stop` | Gdy Claude kończy odpowiedź |

### Konfiguracja `.claude/settings.json`

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "echo '[Hook] Bash executed'"
          }
        ]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "echo '[Hook] Claude stopped'"
          }
        ]
      }
    ]
  }
}
```

### Hooki przydatne w tym repo

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write",
        "hooks": [
          {
            "type": "command",
            "command": "cd /Users/krzysztof.pilat/Documents/GitHub/ai_devs_4 && python -m py_compile \"$CLAUDE_TOOL_INPUT_FILE_PATH\" 2>&1 || true"
          }
        ]
      }
    ]
  }
}
```

> **Uwaga:** Hook `command` otrzymuje zmienne środowiskowe z kontekstem narzędzia
> (np. `CLAUDE_TOOL_INPUT_FILE_PATH` dla Write). Hooki uruchamiane są jako procesy shell.

---

## Referencyjna implementacja agenta

Najlepszy przykład pełnego wzorca agentowego: `week1/d2_findhim.py`
- używa `make_submit_tool`
- używa `run_agent`
- pre-oblicza geodane w Python (nie w LLM)
- przekazuje gotowe wyniki do LLM w system_prompt

---

## Przepływ odpowiedzi i flag

```
main()
  │
  ├── run_agent(client, system_prompt, TOOLS_REGISTRY)
  │     │
  │     └── wewnętrznie wywołuje make_submit_tool handler
  │           → ai_devs.send_answer(task, answer)
  │                 → POST https://hub.ag3nts.org/verify
  │                       → {"code": 0, "message": "{FLG:NAZWA}"}
  │
  └── ai_devs.extract_flag(result)  # → "{FLG:NAZWA}" lub None
```
