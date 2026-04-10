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
├── week1/
│   ├── d1_people.py            # D1: filtrowanie CSV + tagowanie zawodów przez LLM
│   ├── d2_findhim.py           # D2: agent śledczy — znajdź podejrzanego przy elektrowni
│   ├── d3_proxy.py             # D3: serwer Flask z sesyjną pamięcią agenta
│   ├── d4_sendit.py            # D4: budowanie struktury danych z wyliczoną datą WDP
│   └── d5_railway.py           # D5: zarządzanie połączeniami kolejowymi przez API
│
├── week2/
│   ├── d1_categorize.py        # D1: klasyfikacja towarów DNG/NEU z limitem 100 tokenów
│   ├── d2_electricity.py       # D2: solver łamigłówki elektrycznej 3×3 (model połączeń)
│   ├── d3_failure.py           # D3: kompresja logów awarii elektrowni do ≤ 1500 tokenów
│   ├── d4_mailbox.py           # D4: przeszukiwanie skrzynki zmail — data, hasło, kod SEC-
│   └── d5_drone.py             # D5: sterowanie dronem — zniszczenie tamy w sektorze (2,4)
│
└── week3/
    ├── d1_evaluation.py        # D1: detekcja anomalii w 9 999 odczytach sensorów (programistyczna + LLM)
    ├── d2_firmware.py          # D2: agent shell — uruchomienie sterownika cooler.bin na zdalnej VM
    ├── d3_reactor.py           # D3: greedy robot navigation — omijanie bloków reaktora
    ├── d4_negotiations.py      # D4: serwer narzędzi dla agenta Centrali
    └── d5_savethem.py          # D5: planowanie trasy do Skolwina — optymalna prędkość vs. zasoby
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
# Tydzień 1
python -m week1.d1_people
python -m week1.d2_findhim
python -m week1.d3_proxy
python -m week1.d4_sendit
python -m week1.d5_railway

# Tydzień 2
python -m week2.d1_categorize
python -m week2.d2_electricity
python -m week2.d3_failure
python -m week2.d4_mailbox
python -m week2.d5_drone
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
| 1 | D3 | `week1/d3_proxy.py` | Serwer Flask z sesyjną pamięcią agenta — proxy do API kursu |
| 1 | D4 | `week1/d4_sendit.py` | Budowanie struktury danych z wyliczoną datą WDP |
| 1 | D5 | `week1/d5_railway.py` | Zarządzanie połączeniami kolejowymi przez API kursu |
| 2 | D1 | `week2/d1_categorize.py` | Klasyfikacja towarów DNG/NEU: limit 100 tokenów/prompt, LLM iteracyjnie poprawia prompt |
| 2 | D2 | `week2/d2_electricity.py` | Puzzle elektryczne 3×3: model kształtów złączek, brute-force po przestrzeni rotacji |
| 2 | D3 | `week2/d3_failure.py` | Kompresja logów awarii elektrowni do ≤ 1500 tokenów z priorytetyzacją CRIT > ERRO > WARN |
| 2 | D4 | `week2/d4_mailbox.py` | Przeszukiwanie skrzynki zmail po paginacji — ekstrakcja daty, hasła i kodu SEC-[32] |
| 2 | D5 | `week2/d5_drone.py` | Sterowanie dronem: analiza pikseli drone.png → tama w sektorze (2,4) → destroy + return |
| 3 | D1 | `week3/d1_evaluation.py` | Detekcja anomalii sensorów: programistyczna weryfikacja zakresów + LLM klasyfikacja notatek (9 999 plików → 1 993 unikalnych notatek → 14 wywołań LLM) |
| 3 | D2 | `week3/d2_firmware.py` | Agent shell: eksploracja zdalnej VM, rekonfiguracja settings.ini, uruchomienie cooler.bin |
| 3 | D3 | `week3/d3_reactor.py` | Nawigacja robota przez reaktor: greedy algorithm (right/wait/left) na podstawie pozycji bloków i kierunku ruchu |
| 3 | D4 | `week3/d4_negotiations.py` | Serwer narzędzi dla agenta Centrali: keyword search + LLM disambiguation na CSV, eksponowany przez ngrok |
| 3 | D5 | `week3/d5_savethem.py` | Planowanie trasy do Skolwina: toolsearch → pojazd, mapa, zasoby → optymalna ścieżka (paliwo vs. jedzenie) |
| 4 | D1 | `week4/d1_okoeditor.py` | Modyfikacja systemu OKO przez API: zmiana klasyfikacji raportu, zaznaczenie zadania, dodanie incydentu |
| 4 | D2 | `week4/d2_windpower.py` | Harmonogram turbiny wiatrowej: analiza prognozy, ochrona przed wichurą, optymalny slot produkcji energii (limit 40s) |
| 4 | D3 | `week4/d3_domatowo.py` | Akcja ewakuacyjna w Domatowie: analiza mapy 11x11, trasowanie transporterem, inspekcja bloków, wezwanie helikoptera (300pt budżet) |
| 4 | D4 | `week4/d4_filesystem.py` | Wirtualny system plików: analiza notatek Natana → /miasta (JSON zapotrzebowania), /osoby (zarządcy + linki), /towary (sprzedawcy) — batch w 1 requescie |
| 4 | D5 | `week4/d5_foodwarehouse.py` | Magazyn żywności: zapytania do SQLite (tabele, użytkownicy, kody destination), generowanie podpisów SHA1, tworzenie zamówień dla miast z food4cities.json |
| 5 | D1 | `week5/d1_radiomonitoring.py` | Nasłuch radiowy: start→listen loop→router (tekst/JSON/binarka)→analiza LLM→transmit raportu (cityName, cityArea, warehousesCount, phoneNumber) |
| 5 | D2 | `week5/d2_phonecall.py` | Rozmowa audio z operatorem: TTS→wysłanie audio→transkrypcja odpowiedzi→identyfikacja przejezdnej drogi→wyłączenie monitoringu ⚠️ WIP - TTS detection issue |
