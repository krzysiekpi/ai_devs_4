"""
AI Devs 4 - Tydzień 4, Zadanie 3: domatowo
Akcja ewakuacyjna partyzanta w ruinach Domatowa. Mapa 11x11.

Strategia (156pt z 300pt budżetu):
  1. reset + searchSymbol B3 → znajdź wszystkie 3-piętrowe bloki
  2. Utwórz 1 transporter z 3 zwiadowcami (A6, koszt=20pt)
  3. Przewieź kolejno do 3 klastrów block3: gp1(F1-G2), gp2(A10-C11), gp3(H10-I11)
  4. Wysadź 1 zwiadowcę przy każdym klastrze (dismount)
  5. Każdy zwiadowca inspekcjonuje swoje bloki (inspect 1pt/pole + move 7pt/krok)
  6. Sprawdzaj getLogs po każdej inspekcji → gdy znaleziono partyzanta: callHelicopter

Koszty:
  - create transporter + 3 scouts: 5+15=20pt
  - transporter move ~24pt
  - 3 grupy inspekcji: 32+48+32=112pt
  - Razem: ~156pt (limit 300pt)
"""
import logging
import sys
import time

import requests

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "domatowo"
VERIFY_URL = "https://hub.ag3nts.org/verify"
API_KEY = ai_devs.API_KEY


def call(answer: dict) -> dict:
    # Nie używamy hub_post_with_retry — API zwraca 4xx w niektórych stanach błędu
    r = requests.post(
        VERIFY_URL,
        json={"apikey": API_KEY, "task": TASK, "answer": answer},
        timeout=30,
    )
    return r.json()


def get_objects() -> dict[str, dict]:
    """Zwraca dict {hash: {type, position}} dla wszystkich jednostek."""
    r = call({"action": "getObjects"})
    objects = {}
    items = r.get("objects") or r.get("units") or r.get("data") or []
    if isinstance(items, list):
        for obj in items:
            h = obj.get("hash") or obj.get("id") or obj.get("object")
            if h:
                objects[h] = obj
    elif isinstance(items, dict):
        objects = items
    log.info("Objects: %s", {h: (o.get("type"), o.get("position")) for h, o in objects.items()})
    return objects


def find_partisan_in_logs() -> str | None:
    """Sprawdza getLogs czy partyzant został znaleziony. Zwraca koordynaty lub None."""
    r = call({"action": "getLogs"})
    logs = r.get("logs") or r.get("entries") or r.get("data") or []
    log.debug("Logs: %s", logs)

    NEGATIVE = ["nie ma", "brak", "nie stwierdzono", "pusto", "nic tu", "nie znalezion",
                "brak celu", "brak obecności", "nie ma celu", "pustka"]
    POSITIVE = ["znaleźliśmy", "znalazłem", "znaleziono", "znalazł", "znaleźli",
                "osobę", "mężczyzna", "kobieta", "partisan", "survivor",
                "found", "schowany", "ukryt", "ukryta", "dłuższym przeszukaniu"]

    for entry in logs:
        msg = str(entry.get("msg", "")).lower()
        # Pomiń wpisy z negacją
        if any(neg in msg for neg in NEGATIVE):
            continue
        # Szukaj pozytywnych wskaźników obecności
        if any(pos in msg for pos in POSITIVE):
            position = (
                entry.get("position")
                or entry.get("field")
                or entry.get("location")
                or entry.get("coordinate")
            )
            log.info("Partisan found! Log entry: %s", entry)
            if position:
                return str(position)
    return None


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 4.3: %s", TASK)
    log.info("=" * 60)

    # 1. Reset + znajdź block3 przez searchSymbol
    call({"action": "reset"})
    log.info("Reset done")

    sym_r = call({"action": "searchSymbol", "symbol": "B3"})
    log.info("searchSymbol B3: %s", sym_r)
    raw_found = (
        sym_r.get("fields")
        or sym_r.get("positions")
        or sym_r.get("results")
        or sym_r.get("found")
        or []
    )
    # found może być listą dictów {"symbol":..., "position":...} lub stringów
    block3_positions = []
    for item in raw_found:
        if isinstance(item, dict):
            block3_positions.append(item.get("position") or item.get("field") or "")
        else:
            block3_positions.append(str(item))
    block3_positions = [p for p in block3_positions if p]
    log.info("Block3 positions: %s", block3_positions)

    # Hardcoded na podstawie analizy mapy (jako fallback)
    if not block3_positions:
        block3_positions = [
            "F1", "G1", "F2", "G2",          # Area 1: top center
            "A10", "B10", "C10",              # Area 2: bottom left
            "A11", "B11", "C11",              #
            "H10", "I10",                     # Area 3: bottom right
            "H11", "I11",
        ]
        log.info("Using hardcoded block3 positions")

    # Grupuj block3 wg obszarów
    area1 = [p for p in block3_positions if p[0] in "FGHI" and int(p[1:]) <= 3]
    area2 = [p for p in block3_positions if p[0] in "ABC" and int(p[1:]) >= 9]
    area3 = [p for p in block3_positions if p[0] in "GHIJ" and int(p[1:]) >= 9]

    # Uzupełnij jeśli kategoryzacja nie zadziałała
    if not area1:
        area1 = ["F2", "G2", "G1", "F1"]
    if not area2:
        area2 = ["B10", "A10", "A11", "B11", "C11", "C10"]
    if not area3:
        area3 = ["H10", "I10", "I11", "H11"]

    log.info("Area1 (top): %s", area1)
    log.info("Area2 (bot-left): %s", area2)
    log.info("Area3 (bot-right): %s", area3)

    # 2. Utwórz transporter z 3 zwiadowcami
    cr = call({"action": "create", "type": "transporter", "passengers": 3})
    log.info("Create transporter: %s", cr)
    time.sleep(0.3)

    # Wyciągnij hashe bezpośrednio z create response
    t_hash = cr.get("object") or cr.get("hash") or cr.get("id")
    crew = cr.get("crew") or []
    scout_hashes = [m.get("id") or m.get("hash") for m in crew if m.get("role") == "scout"]
    if not t_hash:
        log.error("Brak transportera! Response: %s", cr)
        return False
    log.info("Transporter hash: %s, scouts: %s", t_hash, scout_hashes)

    # Przypisz zwiadowców (kolejność z crew[])
    s1_hash = scout_hashes[0] if len(scout_hashes) > 0 else None
    s2_hash = scout_hashes[1] if len(scout_hashes) > 1 else None
    s3_hash = scout_hashes[2] if len(scout_hashes) > 2 else None
    log.info("Scout hashes: s1=%s s2=%s s3=%s", s1_hash, s2_hash, s3_hash)

    # 3. Jedź do Area 1 (E2 — droga przy F2/G2)
    log.info("Moving transporter to E2 (near area1)")
    r = call({"action": "move", "object": t_hash, "where": "E2"})
    log.info("Move to E2: %s", r)
    time.sleep(0.3)

    # 4. Wysadź 1 zwiadowcę (dismount)
    r = call({"action": "dismount", "object": t_hash, "passengers": 1})
    log.info("Dismount at E2: %s", r)
    time.sleep(0.3)

    # 5. Jedź do Area 2 (B9 — droga przy A10-C11)
    log.info("Moving transporter to B9 (near area2)")
    r = call({"action": "move", "object": t_hash, "where": "B9"})
    log.info("Move to B9: %s", r)
    time.sleep(0.3)

    r = call({"action": "dismount", "object": t_hash, "passengers": 1})
    log.info("Dismount at B9: %s", r)
    time.sleep(0.3)

    # 6. Jedź do Area 3 (H9 — droga przy H10-I11)
    log.info("Moving transporter to H9 (near area3)")
    r = call({"action": "move", "object": t_hash, "where": "H9"})
    log.info("Move to H9: %s", r)
    time.sleep(0.3)

    r = call({"action": "dismount", "object": t_hash, "passengers": 1})
    log.info("Dismount at H9: %s", r)
    time.sleep(0.3)

    # 7. Inspekcja block3 — przeszukaj wszystkie 3 obszary
    def inspect_area(scout_hash: str | None, positions: list[str]) -> str | None:
        """Wyślij scout do każdego pola i inspekcjonuj. Zwraca koordynaty jeśli znaleziono."""
        if not scout_hash:
            log.warning("No scout hash for this area!")
            return None

        for pos in positions:
            log.info("Scout %s...%s moving to %s", scout_hash[:8], scout_hash[-4:], pos)
            r = call({"action": "move", "object": scout_hash, "where": pos})
            log.info("Move result: code=%s", r.get("code"))
            time.sleep(0.2)

            r = call({"action": "inspect", "object": scout_hash})
            log.info("Inspect %s: %s", pos, r)
            time.sleep(0.2)

            found = find_partisan_in_logs()
            if found:
                return found

            # inspect response nie zawiera szczegółów — szczegóły są w getLogs

        return None

    log.info("--- Inspecting Area 1 (top center) ---")
    found_at = inspect_area(s1_hash, area1)
    if found_at:
        log.info("Calling helicopter to %s", found_at)
        heli_r = call({"action": "callHelicopter", "destination": found_at})
        log.info("Helicopter: %s", heli_r)
        flag = ai_devs.extract_flag(heli_r)
        if flag:
            log.info("Flaga: %s", flag)
            return True

    log.info("--- Inspecting Area 2 (bottom left) ---")
    found_at = inspect_area(s2_hash, area2)
    if found_at:
        log.info("Calling helicopter to %s", found_at)
        heli_r = call({"action": "callHelicopter", "destination": found_at})
        log.info("Helicopter: %s", heli_r)
        flag = ai_devs.extract_flag(heli_r)
        if flag:
            log.info("Flaga: %s", flag)
            return True

    log.info("--- Inspecting Area 3 (bottom right) ---")
    found_at = inspect_area(s3_hash, area3)
    if found_at:
        log.info("Calling helicopter to %s", found_at)
        heli_r = call({"action": "callHelicopter", "destination": found_at})
        log.info("Helicopter: %s", heli_r)
        flag = ai_devs.extract_flag(heli_r)
        if flag:
            log.info("Flaga: %s", flag)
            return True

    # Sprawdź końcowe logi i koszty
    log.warning("Nie znaleziono partyzanta po inspekcji wszystkich block3!")
    logs_r = call({"action": "getLogs"})
    log.info("Final logs: %s", logs_r)
    exp_r = call({"action": "expenses"})
    log.info("Expenses: %s", exp_r)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
