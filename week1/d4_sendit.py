"""
AI Devs 4 - Tydzień 1, Zadanie 4: sendit
Wypełnienie i przesłanie deklaracji transportu SPK.

Analiza:
- Trasa: Gdańsk -> Żarnowiec = kod X-01 (80 km, wyłączona - ale dozwolona dla kat. A i B)
- Zawartość: kasety z paliwem do reaktora = Kategoria A (Strategiczna)
- Kategoria A: opłata bazowa = 0 PP (pokrywana przez System)
- Kategoria A: opłata za dodatkowe wagony = nie jest naliczana
- Waga 2800 kg: standardowy skład = 2 wagony x 500 kg = 1000 kg
  Potrzeba: ceil(2800/500) = 6 wagonów, dodatkowe = 6 - 2 = 4
- WDP = 4 (Wagony Dodatkowe Płatne - liczba, choć dla kat. A bez opłat)
- Kwota = 0 PP (System pokrywa całość dla kat. A)
"""

import datetime
import logging
import sys

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def build_declaration() -> str:
    today = datetime.date.today().strftime("%Y-%m-%d")
    declaration = (
        "SYSTEM PRZESYŁEK KONDUKTORSKICH - DEKLARACJA ZAWARTOŚCI\n"
        "======================================================\n"
        f"DATA: {today}\n"
        "PUNKT NADAWCZY: Gdańsk\n"
        "------------------------------------------------------\n"
        "NADAWCA: 450202122\n"
        "PUNKT DOCELOWY: Żarnowiec\n"
        "TRASA: X-01\n"
        "------------------------------------------------------\n"
        "KATEGORIA PRZESYŁKI: A\n"
        "------------------------------------------------------\n"
        "OPIS ZAWARTOŚCI (max 200 znaków): kasety z paliwem do reaktora\n"
        "------------------------------------------------------\n"
        "DEKLAROWANA MASA (kg): 2800\n"
        "------------------------------------------------------\n"
        "WDP: 4\n"
        "------------------------------------------------------\n"
        "UWAGI SPECJALNE: brak\n"
        "------------------------------------------------------\n"
        "KWOTA DO ZAPŁATY: 0 PP\n"
        "------------------------------------------------------\n"
        "OŚWIADCZAM, ŻE PODANE INFORMACJE SĄ PRAWDZIWE.\n"
        "BIORĘ NA SIEBIE KONSEKWENCJĘ ZA FAŁSZYWE OŚWIADCZENIE.\n"
        "======================================================"
    )
    return declaration


def main() -> bool:
    declaration = build_declaration()
    log.info("=== DEKLARACJA ===\n%s\n==================", declaration)

    result = ai_devs.send_answer("sendit", {"declaration": declaration})
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi: %s", result)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
