"""
AI Devs 4 - Tydzień 1, Zadanie 5: railway
Aktywacja trasy X-01 przez API.

Sekwencja z dokumentacji API (help):
1. reconfigure(route=X-01) - włącz tryb rekonfiguracji
2. setstatus(route=X-01, value=RTOPEN) - ustaw trasę jako otwartą
3. save(route=X-01) - zapisz i wyjdź z trybu rekonfiguracji

Obsługa błędów HTTP (503, 429) delegowana do ai_devs.hub_post_with_retry().
"""

import logging
import re
import sys

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

ROUTE = "X-01"


def call_api(action: str, extra: dict = None) -> dict:
    """Wysyła akcję do API railway. Retry (503/429) obsługuje hub_post_with_retry."""
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": "railway",
        "answer": {"action": action, **(extra or {})},
    }
    log.info(f"→ {action} {extra or ''}")
    data = ai_devs.hub_post_with_retry(ai_devs.VERIFY_URL, payload)
    log.info(f"← {data}")

    # Wykryj flagę w odpowiedzi
    if "{FLG:" in str(data):
        match = re.search(r"\{FLG:[^}]+\}", str(data))
        if match:
            log.info(f"\n{'='*50}\n  FLAGA: {match.group()}\n{'='*50}\n")

    return data


def safe_call(action: str, extra: dict = None) -> dict:
    """Wywołuje akcję i loguje błędy logiczne API (zła kolejność itp.)."""
    result = call_api(action, extra)
    if result.get("ok") is False:
        err = result.get("error") or result.get("message") or str(result)
        log.warning(f"  API error: {err}")
    return result


def main():
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY w .env")
        sys.exit(1)

    log.info(f"Aktywacja trasy {ROUTE}")
    log.info("=" * 50)

    log.info("Krok 0: sprawdzam aktualny status")
    status = safe_call("getstatus", {"route": ROUTE})
    log.info(f"Aktualny status: {status}")

    log.info("Krok 1: reconfigure")
    r1 = safe_call("reconfigure", {"route": ROUTE})
    if not r1.get("ok"):
        log.error(f"reconfigure failed: {r1}")
        sys.exit(1)

    log.info("Krok 2: setstatus RTOPEN")
    r2 = safe_call("setstatus", {"route": ROUTE, "value": "RTOPEN"})
    if not r2.get("ok"):
        log.error(f"setstatus failed: {r2}")
        sys.exit(1)

    log.info("Krok 3: save")
    r3 = safe_call("save", {"route": ROUTE})
    log.info(f"Wynik save: {r3}")

    log.info("Sprawdzam finalny status")
    final = safe_call("getstatus", {"route": ROUTE})
    log.info(f"Finalny status: {final}")

    log.info("Gotowe!")


if __name__ == "__main__":
    main()
