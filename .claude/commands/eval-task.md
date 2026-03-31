# Ewaluacja zadania AI Devs 4 z promptfoo

Uruchamiasz ewaluację promptfoo dla zadania: `$ARGUMENTS`

## Kroki do wykonania

1. **Sparsuj argumenty** — określ numer tygodnia, numer dnia i nazwę zadania.
   Format: `weekN dM nazwa` lub `weekN/dM_nazwa.py`.
   Jeśli argumenty są niekompletne, zapytaj użytkownika.

2. **Sprawdź czy plik zadania istnieje** — `weekN/dM_nazwa.py`.
   Jeśli nie istnieje, poinformuj użytkownika i zakończ.

3. **Sprawdź czy config ewaluacji istnieje** — `evals/weekN_dM_nazwa.yaml`.
   - Jeśli tak: uruchom istniejący config.
   - Jeśli nie: utwórz scaffolding (patrz poniżej).

4. **Scaffold nowego configa** (jeśli brak):

   a) Utwórz katalog `evals/` jeśli nie istnieje.

   b) Przeczytaj `weekN/dM_nazwa.py` — zidentyfikuj:
      - `TASK` = nazwa zadania (dla send_answer)
      - `system_prompt` przekazywany do agenta
      - typ odpowiedzi (flaga `{FLG:...}`, JSON, lista, etc.)

   c) Utwórz `evals/weekN_dM_nazwa.yaml`:

```yaml
description: "Ewaluacja zadania N.M: nazwa"

providers:
  - openai:gpt-4o-mini
  - openai:gpt-4.1-mini

prompts:
  - "{{prompt}}"

tests:
  - vars:
      prompt: "Uruchom zadanie i znajdź flagę"
    assert:
      - type: regex
        value: "\\{FLG:[A-Z0-9_]+\\}"
        metric: flag_found
      - type: llm-rubric
        value: "Agent wykonał zadanie poprawnie i zwięźle"
        threshold: 0.7
        metric: quality
      - type: cost
        threshold: 0.10
      - type: latency
        threshold: 60000
```

5. **Uruchom ewaluację**:

```bash
npx promptfoo eval --config evals/weekN_dM_nazwa.yaml
```

6. **Wyświetl wyniki** — podaj podsumowanie:
   - Ile testów przeszło / nie przeszło
   - Który model wypadł lepiej (jeśli porównanie)
   - Jaki był koszt i czas

7. **Opcjonalnie otwórz UI**:

```bash
npx promptfoo view
```

## Best practices dla asercji w tym repo

| Typ odpowiedzi | Rekomendowane asercje |
|----------------|----------------------|
| Flaga `{FLG:...}` | `regex: \\{FLG:[A-Z]+\\}` |
| JSON z kluczami | `is-json` + `python: 'key' in json.loads(output)` |
| Lista miast/nazw | `contains-any` + `llm-rubric` |
| Kod SQL/Python | `is-sql` / `python` z exec sandbox |
| Dowolna jakość | `llm-rubric` z threshold 0.7–0.9 |

## Uwagi

- Ewaluacje NIE wysyłają prawdziwych odpowiedzi do Centrali — to testy lokalne.
- Jeśli chcesz testować faktycznego agenta (end-to-end), stwórz Python provider
  w `evals/providers/weekN_dM_provider.py` wg wzorca z CLAUDE.md.
- Konfiguracje `evals/` trafiają do gita — są wartościowym dokumentem zachowania agenta.
