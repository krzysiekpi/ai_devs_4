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
    flag = ai_devs.extract_flag(data)
    if flag:
        log.info("\n%s\n  FLAGA: %s\n%s", "=" * 50, flag, "=" * 50)

    return data


def safe_call(action: str, extra: dict = None) -> dict:
    """Wywołuje akcję i loguje błędy logiczne API (zła kolejność itp.)."""
    result = call_api(action, extra)
    if result.get("ok") is False:
        err = result.get("error") or result.get("message") or str(result)
        log.warning(f"  API error: {err}")
    return result


def main() -> bool:
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY w .env")
        return False

    log.info(f"Aktywacja trasy {ROUTE}")
    log.info("=" * 50)

    responses = []

    log.info("Krok 0: sprawdzam aktualny status")
    status = safe_call("getstatus", {"route": ROUTE})
    log.info(f"Aktualny status: {status}")
    responses.append(status)

    log.info("Krok 1: reconfigure")
    r1 = safe_call("reconfigure", {"route": ROUTE})
    responses.append(r1)
    if not r1.get("ok"):
        log.error(f"reconfigure failed: {r1}")
        return False

    log.info("Krok 2: setstatus RTOPEN")
    r2 = safe_call("setstatus", {"route": ROUTE, "value": "RTOPEN"})
    responses.append(r2)
    if not r2.get("ok"):
        log.error(f"setstatus failed: {r2}")
        return False

    log.info("Krok 3: save")
    r3 = safe_call("save", {"route": ROUTE})
    responses.append(r3)
    log.info(f"Wynik save: {r3}")

    log.info("Sprawdzam finalny status")
    final = safe_call("getstatus", {"route": ROUTE})
    responses.append(final)
    log.info(f"Finalny status: {final}")

    log.info("Gotowe!")

    for resp in responses:
        flag = ai_devs.extract_flag(resp)
        if flag:
            log.info("Flaga: %s", flag)
            return True
    log.warning("Brak flagi w odpowiedziach API.")
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
