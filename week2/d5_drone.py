"""
AI Devs 4 - Tydzień 2, Zadanie 5: drone

Analiza pikseli drone.png wykazała, że zapora (tama) znajduje się
w sektorze siatki (2, 4) — ciemnoniebieska plama w prawej dolnej
ćwiartce mapy (piksele ~840-1050 × 875-921 na obrazie 1920×929).

Siatka: 5 kolumn × 4 wiersze, linie siatki narysowane czerwonym kolorem.
Pionowe linie siatki w pikselach: x ≈ 640, 962, 1278.
Poziome linie siatki w pikselach: y ≈ 233, 463, 694.
Centroid tamy (piksel): (~940, ~901) → kolumna 2 (640<940<962), wiersz 4 (901>694).

Wymagane instrukcje (potwierdzone eksperymentalnie):
- set(100%)   — moc silników (domyślnie 0%, dron nie odleci)
- set(100m)   — wysokość lotu (potrzebna do ominięcia drzew)
- set(destroy) + set(return) muszą pojawić się PRZED flyToLocation
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "drone"

# Lokalizacja tamy potwierdzona analizą pikseli + testami API
DAM_SECTOR_X = 2
DAM_SECTOR_Y = 4


def send_drone_instructions(instructions: list[str]) -> dict:
    """Wysyła sekwencję instrukcji do API drona i zwraca odpowiedź."""
    log.info("Wysyłam instrukcje: %s", instructions)
    result = ai_devs.send_answer(TASK, {"instructions": instructions})
    log.info("Odpowiedź: %s", result)
    return result


def main() -> bool:
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY — ustaw w pliku .env")
        sys.exit(1)

    log.info("=" * 70)
    log.info("Zadanie 5: drone — niszczenie tamy w sektorze (%d, %d)",
             DAM_SECTOR_X, DAM_SECTOR_Y)
    log.info("=" * 70)

    instructions = [
        "hardReset",
        "set(engineON)",
        "set(100%)",                                    # moc silników
        "set(100m)",                                    # wysokość — omija drzewa
        "setDestinationObject(PWR6132PL)",              # cel misji (elektrownia)
        f"set({DAM_SECTOR_X},{DAM_SECTOR_Y})",          # sektor lądowania (tama)
        "set(destroy)",                                 # cel: zniszczenie
        "set(return)",                                  # cel: powrót
        "flyToLocation",                                # wykonaj lot (musi być na końcu)
    ]

    result = send_drone_instructions(instructions)
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Sukces! Flaga: %s", flag)
        return True

    log.warning("Brak flagi w odpowiedzi: %s", result)
    return False


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        log.info("Przerwano")
        sys.exit(1)
    except Exception as exc:
        log.exception("Nieoczekiwany błąd: %s", exc)
        sys.exit(1)
