# Scaffoldowanie nowego zadania AI Devs 4

Tworzysz nowy skrypt zadania dla kursu AI Devs 4. Argumenty: `$ARGUMENTS`
(format: `week3 d2 nazwa_zadania` lub samo `week3/d2_nazwa.md`).

## Kroki do wykonania

1. **Sparsuj argumenty** — określ numer tygodnia, numer dnia i nazwę zadania z `$ARGUMENTS`.
   Jeśli argumenty są niekompletne, zapytaj użytkownika.

2. **Sprawdź czy `weekN/__init__.py` istnieje** — jeśli nie, utwórz pusty plik.

3. **Utwórz `weekN/dM_nazwa.py`** z poniższym szablonem (wypełnij N, M, nazwa):

```python
"""
AI Devs 4 - Tydzień N, Zadanie M: nazwa
TODO: opisz tu co robi zadanie i jaką strategię stosuje.
"""
import logging
import sys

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

TASK = "nazwa_zadania"  # TODO: uzupełnij nazwę zadania z kursu

# TODO: dodaj narzędzia specyficzne dla zadania
TOOLS_REGISTRY = {
    "submit_answer": make_submit_tool(
        task=TASK,
        answer_properties={
            "answer": {"type": "string", "description": "Odpowiedź do Centrali"},
        },
        required=["answer"],
        answer_mapper=lambda args: {"answer": args["answer"]},
    ),
}


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie N.M: %s", TASK)
    log.info("=" * 60)

    # TODO: pobierz dane wejściowe jeśli potrzebne
    # data = ai_devs.fetch_json(ai_devs.data_url("plik.json"))

    result = run_agent(
        client=OpenAIClient(),
        system_prompt=(
            "TODO: opisz tu zadanie dla agenta. "
            "Wywołaj submit_answer gdy znajdziesz odpowiedź."
        ),
        tools_registry=TOOLS_REGISTRY,
    )

    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi w odpowiedzi: %s", result)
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

4. **Zaktualizuj tabelę zadań w README.md** — dodaj wiersz:
   `| N | DM | \`weekN/dM_nazwa.py\` | TODO: opis |`

5. **Poinformuj użytkownika** co zostało utworzone i jak uruchomić:
   ```
   python -m weekN.dM_nazwa
   ```

6. **Zapytaj użytkownika** jakie narzędzia będą potrzebne i czy chce żebyś
   od razu dodał je do `TOOLS_REGISTRY`.
