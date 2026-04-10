"""
AI Devs 4 - Tydzień 4, Zadanie 4: filesystem
Logiczne uporządkowanie notatek Natana w wirtualnym systemie plików.

Strategia (deterministyczna):
  1. Pobierz natan_notes.zip i wyparsuj ręcznie 3 pliki TXT
  2. reset → createDirectory x3 → createFile /miasta/* → createFile /osoby/* + /towary/*
  3. Wywołaj done → odbierz flagę

Dane:
  - ogłoszenia.txt → /miasta/{miasto}: JSON z potrzebami i ilościami
  - rozmowy.txt    → /osoby/{imie_nazwisko}: imię, nazwisko, link do miasta
  - transakcje.txt → /towary/{towar}: linki do miast sprzedających dany towar
"""
import json
import logging
import sys

import requests

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "filesystem"
VERIFY_URL = "https://hub.ag3nts.org/verify"
API_KEY = ai_devs.API_KEY


def call(answer) -> dict:
    """Wysyła pojedynczą akcję lub listę akcji (batch_mode)."""
    r = requests.post(
        VERIFY_URL,
        json={"apikey": API_KEY, "task": TASK, "answer": answer},
        timeout=30,
    )
    return r.json()


# ---------------------------------------------------------------------------
# Dane wyekstrahowane z notatek Natana (ręcznie / deterministycznie)
# ---------------------------------------------------------------------------

# /miasta/{nazwa} → JSON z towarami potrzebnymi miastu (klucze bez polskich znaków)
MIASTA = {
    "opalino":   {"chleb": 45,  "woda": 120, "mlotek": 6},
    "domatowo":  {"makaron": 60, "woda": 150, "lopata": 8},
    "brudzewo":  {"ryz": 55,   "woda": 140, "wiertarka": 5},
    "darzlubie": {"wolowina": 25, "woda": 130, "kilof": 7},
    "celbowo":   {"kurczak": 40, "woda": 125, "mlotek": 6},
    "mechowo":   {"ziemniak": 100, "kapusta": 70, "marchew": 65, "woda": 165, "lopata": 9},
    "puck":      {"chleb": 50,  "ryz": 45, "woda": 175, "wiertarka": 7},
    "karlinkowo": {"makaron": 52, "wolowina": 22, "ziemniak": 95, "woda": 155, "kilof": 6},
}

# /osoby/{plik} → (imię nazwisko, nazwa_pliku_miasta)
OSOBY = {
    "natan_rams":    ("Natan Rams",    "domatowo"),
    "iga_kapecka":   ("Iga Kapecka",   "opalino"),
    "rafal_kisiel":  ("Rafal Kisiel",  "brudzewo"),
    "marta_frantz":  ("Marta Frantz",  "darzlubie"),
    "oskar_radtke":  ("Oskar Radtke",  "celbowo"),
    "eliza_redmann": ("Eliza Redmann", "mechowo"),
    "damian_kroll":  ("Damian Kroll",  "puck"),
    "lena_konkel":   ("Lena Konkel",   "karlinkowo"),
}

# /towary/{towar} → lista miast, które ten towar sprzedają
# Źródło: transakcje.txt (lewa kolumna = sprzedawca)
TOWARY: dict[str, list[str]] = {
    "ryz":       ["darzlubie", "opalino", "karlinkowo"],
    "marchew":   ["puck"],
    "chleb":     ["domatowo", "celbowo", "brudzewo"],
    "wolowina":  ["opalino"],
    "kilof":     ["puck", "mechowo", "celbowo"],
    "wiertarka": ["karlinkowo", "domatowo"],
    "maka":      ["brudzewo", "mechowo"],
    "mlotek":    ["karlinkowo", "mechowo"],
    "makaron":   ["opalino"],
    "kapusta":   ["celbowo"],
    "ziemniak":  ["domatowo", "darzlubie"],
    "lopata":    ["brudzewo", "puck"],
    "kurczak":   ["darzlubie"],
}


def build_batch() -> list[dict]:
    """Buduje sekwencję operacji dla batch_mode."""
    ops: list[dict] = []

    # 1. Reset
    ops.append({"action": "reset"})

    # 2. Utwórz katalogi
    for d in ["/miasta", "/osoby", "/towary"]:
        ops.append({"action": "createDirectory", "path": d})

    # 3. Utwórz pliki /miasta/* (muszą istnieć przed linkami)
    for miasto, potrzeby in MIASTA.items():
        ops.append({
            "action": "createFile",
            "path": f"/miasta/{miasto}",
            "content": json.dumps(potrzeby, ensure_ascii=True),
        })

    # 4. Utwórz pliki /osoby/*
    for plik, (pelne_imie, miasto) in OSOBY.items():
        content = f"{pelne_imie}\n[{miasto.capitalize()}](/miasta/{miasto})"
        ops.append({"action": "createFile", "path": f"/osoby/{plik}", "content": content})

    # 5. Utwórz pliki /towary/*
    for towar, sprzedawcy in TOWARY.items():
        links = "\n".join(
            f"[{m.capitalize()}](/miasta/{m})" for m in sprzedawcy
        )
        ops.append({"action": "createFile", "path": f"/towary/{towar}", "content": links})

    return ops


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 4.4: %s", TASK)
    log.info("=" * 60)

    # Zbuduj i wyślij batch
    ops = build_batch()
    log.info("Wysyłam %d operacji w batch_mode...", len(ops))
    r = call(ops)
    log.info("Batch response: %s", r)

    if r.get("code", -1) not in (0, 5, 10, 20, 30, 40, 50, 60, 66, 90):
        # Sprawdź czy to błąd
        if r.get("code", 0) < 0:
            log.error("Batch zakończony błędem: %s", r)
            return False

    # Listuj zawartość jako weryfikacja
    for d in ["/", "/miasta", "/osoby", "/towary"]:
        lr = call({"action": "listFiles", "path": d})
        log.info("listFiles %s: %s", d, lr)

    # Wyślij done
    log.info("Wysyłam done...")
    done_r = call({"action": "done"})
    log.info("Done: %s", done_r)

    flag = ai_devs.extract_flag(done_r)
    if flag:
        log.info("Flaga: %s", flag)
        return True

    log.warning("Brak flagi: %s", done_r)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
