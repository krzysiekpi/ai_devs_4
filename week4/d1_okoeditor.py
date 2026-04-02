"""
AI Devs 4 - Tydzień 4, Zadanie 1: okoeditor
Modyfikacja systemu OKO przez API backend (hub.ag3nts.org/verify):
1. Incydent Skolwin: zmiana kodu MOVE03 → MOVE04 (zwierzęta)
2. Zadanie Skolwin: oznaczenie jako wykonane + treść o zwierzętach
3. Incydent Komarowo: zmiana istniejącego wpisu na MOVE01 (ruch ludzi)
Uwaga: API wymaga 32-znakowych hex ID odkrytych z zalogowanej sesji web.
"""
import logging
import sys
import os

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "okoeditor"
API_KEY = os.getenv("AIDEVS_API_KEY", "")

# IDs odkryte z zalogowanej sesji oko.ag3nts.org
# (login: Zofia / Zofia2026! / AIDEVS_API_KEY)
SKOLWIN_ID = "380792b2c86d9c5be670b3bde48e187b"   # incydent + zadanie + notatka
KOMAROWO_ID = "351c0d9c90d66b4c040fff1259dd191d"  # wolny slot w incydenty


def oko_verify(answer: dict) -> dict:
    """POST do hub.ag3nts.org/verify z akcją OKO editor."""
    return ai_devs.hub_post_with_retry(
        "https://hub.ag3nts.org/verify",
        {"apikey": API_KEY, "task": TASK, "answer": answer},
    )


def update_entry(page: str, entry_id: str, **fields) -> dict:
    """Aktualizuj wpis w OKO na wskazanej stronie."""
    return oko_verify({"page": page, "id": entry_id, "action": "update", **fields})


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 4.1: %s", TASK)
    log.info("=" * 60)

    # 1. Incydent Skolwin: MOVE03 (pojazd+człowiek) → MOVE04 (zwierzęta)
    r = update_entry(
        "incydenty", SKOLWIN_ID,
        title="MOVE04 Trudne do klasyfikacji ruchy nieopodal miasta Skolwin",
        content="Ponowna analiza wykazała, że zarejestrowane obiekty to zwierzęta. #zwierzeta",
    )
    log.info("Incydent Skolwin: %s", r.get("message"))

    # 2. Zadanie Skolwin: oznacz jako wykonane + obserwacja zwierząt
    r = update_entry(
        "zadania", SKOLWIN_ID,
        done="YES",
        title="Zbadanie nagrań z okolic Skolwina",
        content="Analiza potwierdza: obiekty to zwierzęta, nie ludzie ani pojazdy. #zwierzeta",
    )
    log.info("Zadanie Skolwin: %s", r.get("message"))

    # 3. Incydent Komarowo: MOVE01 (ruch ludzi) — nadpisz wolny slot
    r = update_entry(
        "incydenty", KOMAROWO_ID,
        title="MOVE01 Wykryto ruch ludzi w okolicach miasta Komarowo",
        content="Zarejestrowano przemieszczanie się ludzi w rejonie Komarowo.",
    )
    log.info("Incydent Komarowo: %s", r.get("message"))

    # 4. Notatka Skolwin: uzupełnij o zwierzęta
    r = update_entry(
        "notatki", SKOLWIN_ID,
        content="Incydent przy Skolwinie przeklasyfikowany na MOVE04 zwierzęta. #zwierzeta",
    )
    log.info("Notatka Skolwin: %s", r.get("message"))

    # 5. Weryfikacja + flaga
    done_resp = oko_verify({"action": "done"})
    flag = ai_devs.extract_flag(done_resp)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi: %s", done_resp)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
