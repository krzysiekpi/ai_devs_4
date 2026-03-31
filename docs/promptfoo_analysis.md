# Promptfoo — analiza możliwości dla projektu AI Devs 4

Repozytorium: https://github.com/promptfoo/promptfoo
Wersja: 0.121.3
Klonowane do: `promptfoo/` (w katalogu repo, gitignore'owane)

---

## Czym jest promptfoo?

Framework do **ewaluacji i testowania promptów / modeli LLM**. Pozwala:
- porównywać wiele modeli (GPT-4, Claude, Gemini…) na tych samych testach
- automatycznie sprawdzać jakość odpowiedzi (asercje)
- red-teamować modele (generować ataki i szukać podatności)
- budować własne providery i asercje w Pythonie

---

## Pełna lista asercji

### Dopasowanie tekstu

| Typ | Opis |
|-----|------|
| `contains` | Zawiera podstring (case-sensitive) |
| `icontains` | Zawiera podstring (case-insensitive) |
| `contains-all` | Zawiera WSZYSTKIE stringi z tablicy |
| `contains-any` | Zawiera CO NAJMNIEJ JEDEN string z tablicy |
| `icontains-all` / `icontains-any` | j.w. bez uwzględniania wielkości liter |
| `starts-with` | Zaczyna się od podanego stringa |
| `equals` | Dokładnie równa się wartości |
| `regex` | Pasuje do wyrażenia regularnego |
| `levenshtein` | Odległość edycyjna ≤ próg |
| `word-count` | Liczba słów spełnia warunek (`>=`, `<=`, `=`) |

Każdy bazowy typ ma wariant negujący `not-<typ>` (np. `not-contains`).

### Format i struktura

| Typ | Opis |
|-----|------|
| `is-json` | Poprawny JSON |
| `contains-json` | Zawiera poprawny JSON |
| `is-sql` | Poprawny SQL |
| `contains-sql` | Zawiera SQL |
| `is-html` / `contains-html` | Poprawny HTML |
| `is-xml` / `contains-xml` | Poprawny XML |
| `is-refusal` | Odpowiedź jest odmową (np. "Nie mogę pomóc…") |
| `finish-reason` | Powód zakończenia (stop/length/tool_calls) |

### LLM jako sędzia

| Typ | Opis |
|-----|------|
| `llm-rubric` | Dowolna rubrika oceniana przez model (value = treść rubryki) |
| `model-graded-closedqa` | Model ocenia tak/nie czy odpowiedź spełnia kryterium |
| `factuality` | Model sprawdza poprawność faktyczną relative do referencji |
| `answer-relevance` | Model ocenia trafność odpowiedzi do pytania |
| `context-faithfulness` | Odpowiedź jest wierna kontekstowi (RAG) |
| `context-recall` | Kontekst zawiera informacje potrzebne do odpowiedzi |
| `context-relevance` | Kontekst jest trafny względem zapytania |
| `g-eval` | G-Eval framework — własne kroki oceny przez LLM |
| `search-rubric` | Rubrika wzbogacona o wyniki wyszukiwania internetowego |

### Podobieństwo semantyczne

| Typ | Opis |
|-----|------|
| `similar` | Cosine similarity embeddingów ≥ próg |
| `similar:cosine` | Explicit cosine similarity |
| `similar:dot` | Dot product |
| `similar:euclidean` | Odległość euklidesowa |

### Kod

| Typ | Opis |
|-----|------|
| `javascript` | Inline JS lub plik `.js`/`.ts`; zwraca bool/number/GradingResult |
| `python` | **Inline Python lub plik `.py`**; zwraca bool/float/dict |
| `ruby` | Inline Ruby |

### Wydajność i koszt

| Typ | Opis |
|-----|------|
| `latency` | Czas odpowiedzi (ms) ≤ próg |
| `cost` | Koszt API ≤ próg |
| `perplexity` | Perplexity ≤ próg |
| `perplexity-score` | Perplexity jako znormalizowany wynik |

### Walidacja tool calls

| Typ | Opis |
|-----|------|
| `is-valid-openai-function-call` | Poprawny format function call |
| `is-valid-openai-tools-call` | Poprawny format tools call |
| `tool-call-f1` | F1 score porównujący rzeczywiste vs. oczekiwane wywołania |
| `skill-used` | Agent użył konkretnego narzędzia |

### Metryki NLP

| Typ | Opis |
|-----|------|
| `bleu` | BLEU score |
| `rouge-n` | ROUGE-N score |
| `meteor` | METEOR score |
| `gleu` | GLEU score |

### Bezpieczeństwo / moderacja

| Typ | Opis |
|-----|------|
| `moderation` | OpenAI Moderation API lub LlamaGuard |
| `guardrails` | AWS Bedrock Guardrails |
| `classifier` | HuggingFace text classification |

### Agenty i tracing

| Typ | Opis |
|-----|------|
| `trajectory:goal-success` | Agent osiągnął cel |
| `trajectory:tool-used` | Agent użył konkretnego narzędzia |
| `trajectory:tool-args-match` | Agent wywołał narzędzie z pasującymi argumentami |
| `trajectory:tool-sequence` | Agent wywołał narzędzia w oczekiwanej kolejności |
| `trajectory:step-count` | Liczba kroków agenta ≤ próg |
| `trace-error-spans` | Brak error spanów w OpenTelemetry |
| `trace-span-count` | Liczba spanów w granicach |
| `trace-span-duration` | Czas spana w granicach |

### Specjalne

| Typ | Opis |
|-----|------|
| `assert-set` | Grupuje pod-asercje z opcjonalnym progiem i wagą |
| `select-best` | Wybiera najlepszy output spośród wariantów |
| `webhook` | POST do zewnętrznego URL; używa odpowiedzi do pass/fail |
| `human` | Ręczna ocena przez web UI |

### Red team (prefix `promptfoo:redteam:`)

Każdy plugin red team może być użyty jako asercja. Przykłady:
`promptfoo:redteam:hallucination`, `promptfoo:redteam:harmful:hate`,
`promptfoo:redteam:sql-injection`, `promptfoo:redteam:pii`,
`promptfoo:redteam:prompt-extraction`, `promptfoo:redteam:jailbreak`

---

## Interfejsy i sposoby użycia

### CLI

```bash
npx promptfoo eval                    # uruchom ewaluację
npx promptfoo eval --config config.yaml --output results.json
npx promptfoo view                    # web UI z wynikami
npx promptfoo generate assertions     # auto-generuj asercje z outputów
npx promptfoo redteam run             # pełny pipeline red team
```

### JavaScript/TypeScript API

```typescript
import { evaluate } from 'promptfoo';

const results = await evaluate({
  providers: ['openai:gpt-4.1-mini'],
  prompts: ['Odpowiedz na: {{question}}'],
  tests: [
    { vars: { question: 'Co to jest atom?' },
      assert: [{ type: 'contains', value: 'proton' }] }
  ],
});
```

### REST API (localhost:3000 gdy działa `promptfoo view`)

```
GET  /api/results          # lista ewaluacji
GET  /api/results/:id      # szczegóły ewaluacji
POST /api/dataset/generate # generowanie danych testowych
GET  /health               # status serwera
```

### Python — 4 punkty integracji

#### 1. Custom provider (`file://provider.py`)
```python
# provider.py
def call_api(prompt: str, options: dict, context: dict) -> dict:
    response = my_model.generate(prompt)
    return {"output": response.text, "tokenUsage": {...}}
```

```yaml
providers:
  - id: file://provider.py
```

#### 2. Asercja Python (`type: python`)
```python
# assert_quality.py
def get_assert(output: str, context: dict) -> dict:
    score = evaluate_quality(output)
    return {"pass": score > 0.7, "score": score, "reason": f"Quality: {score}"}
```

```yaml
assert:
  - type: python
    value: file://assert_quality.py    # woła get_assert(output, context)
  - type: python
    value: "'flaga' in output.lower()"  # inline
```

#### 3. Generator testów w Pythonie
```python
# generate_tests.py
def generate_tests(config: dict) -> list[dict]:
    return [{"vars": {"q": q}, "assert": [...]} for q in load_questions()]
```

```yaml
tests:
  - path: file://generate_tests.py:generate_tests
```

#### 4. Wywołanie CLI z Pythona
```python
import subprocess
result = subprocess.run(
    ["npx", "promptfoo", "eval", "--config", "config.yaml", "--output", "results.json"],
    capture_output=True, text=True
)
```

---

## Format konfiguracji (promptfooconfig.yaml)

```yaml
description: "Moja ewaluacja"

providers:
  - openai:gpt-4.1-mini
  - anthropic:messages:claude-sonnet-4-6
  - file://my_provider.py

prompts:
  - "{{system_prompt}}\n\nPytanie: {{question}}"
  - file://prompts/v2.txt

defaultTest:                        # domyślne asercje dla wszystkich testów
  assert:
    - type: is-json
    - type: latency
      threshold: 3000

tests:
  - vars:
      question: "Co to jest atom?"
      system_prompt: "Jesteś pomocnym asystentem."
    assert:
      - type: contains
        value: "proton"
      - type: llm-rubric
        value: "Odpowiedź jest naukowa i precyzyjna"
        threshold: 0.8
        metric: quality          # nazwa metryki w UI
        weight: 2                # waga przy agregacji

  - vars:
      question: "Napisz SQL do pobrania użytkowników"
    assert:
      - type: is-sql
      - type: contains
        value: "SELECT"
      - type: python
        value: "len(output) < 500"
```

---

## Co możemy zrobić w AI Devs 4

### 1. Testowanie istniejących agentów
Każdy skrypt zadaniowy można opakować jako **provider** i testować automatycznie:

```python
# providers/week3_d2_firmware.py
def call_api(prompt, options, context):
    # uruchom agenta z promptem
    result = run_firmware_agent(prompt)
    return {"output": result}
```

### 2. Walidacja jakości odpowiedzi agentów
Zamiast ręcznego sprawdzania flag, automatyczne asercje:

```yaml
assert:
  - type: regex
    value: "\{FLG:[A-Z]+\}"
  - type: llm-rubric
    value: "Agent wykonał zadanie bez błędów"
  - type: python
    value: "context['vars']['expected_flag'] in output"
```

### 3. Porównanie OpenAI vs Anthropic
Jedno zadanie → dwa providery → automatyczne porównanie wyników:

```yaml
providers:
  - openai:gpt-4.1-mini
  - anthropic:messages:claude-sonnet-4-6
```

### 4. Red teaming promptów systemowych
Sprawdzenie czy system prompty są odporne na ataki:

```yaml
redteam:
  plugins:
    - promptfoo:redteam:prompt-extraction
    - promptfoo:redteam:jailbreak
    - promptfoo:redteam:hallucination
```

### 5. Generowanie danych testowych
`npx promptfoo generate dataset` → syntetyczne testy dla zadań kursowych.

### 6. Ocena jakości asercji w d1_evaluation.py
Zamiast ręcznego LLM-batch, użyć `factuality` lub `llm-rubric` jako asercji per-rekord:

```yaml
assert:
  - type: factuality
    value: "{{expected_sensor_reading}}"
  - type: context-faithfulness
```

---

## Jak zacząć

```bash
# Instalacja
npm install -g promptfoo
# lub bez instalacji:
npx promptfoo@latest init

# Pierwsza ewaluacja
npx promptfoo eval --config promptfoo_config.yaml
npx promptfoo view
```

Przykłady z repo: `promptfoo/examples/`
Docs: https://www.promptfoo.dev/docs/
