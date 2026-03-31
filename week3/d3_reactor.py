"""
AI Devs 4 - Tydzień 3, Zadanie 3: reactor
Nawigacja robota transportującego moduł chłodzenia przez reaktor (plansza 7×5).

Strategia (deterministyczna, bez LLM):
- Wysyłamy komendy do API: start / right / wait / left
- API zwraca: board (5×7 grid), player (col/row), blocks (col/top_row/bottom_row/direction), reached_goal
- Safety rule: pozycja jest bezpieczna jeśli blok jej NIE zajmuje teraz
  ORAZ nie będzie jej zajmował po następnym kroku (bottom_row=4 i direction="down" → za chwilę row5)
- Greedy: right → wait → left (sprawdzamy bezpieczeństwo każdego ruchu)
"""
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

TASK = "reactor"
COLS = 7
ROWS = 5
GOAL_COL = 7
MAX_STEPS = 300


# ---------------------------------------------------------------------------
# API — wysyłanie komend
# ---------------------------------------------------------------------------

def send_command(cmd: str) -> dict:
    """Wysyła komendę do API reaktora. Obsługuje 409 (kolizja = reset gry)."""
    log.info("→ %s", cmd)
    try:
        return ai_devs.send_answer(TASK, {"command": cmd})
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 409:
            log.warning("409 Conflict — robot zgnieciony lub gra skończona. Reset...")
            return {"code": 409, "message": "conflict", "reached_goal": False, "board": [], "blocks": []}
        raise


# ---------------------------------------------------------------------------
# Parsowanie odpowiedzi API
# ---------------------------------------------------------------------------

def get_robot_col(response: dict) -> int:
    """Zwraca kolumnę robota (1-indexed) z pola 'player'."""
    player = response.get("player", {})
    col = player.get("col", 0)
    if col:
        return int(col)
    # Fallback: szukaj 'P' w board
    board = response.get("board", [])
    if board and len(board) >= ROWS:
        bottom_row = board[ROWS - 1]
        for c, cell in enumerate(bottom_row):
            if cell in ("P", "R", "r"):
                return c + 1
    return 0


def log_board(response: dict) -> None:
    """Drukuje planszę do logu."""
    board = response.get("board", [])
    for r, row in enumerate(board):
        log.info("  row%d: %s", r + 1, "".join(row))


# ---------------------------------------------------------------------------
# Logika bezpieczeństwa
# ---------------------------------------------------------------------------

def col_occupied_at_row5(board: list[list[str]], col_1idx: int) -> bool:
    """Czy wiersz 5 w danej kolumnie jest zajęty przez blok?"""
    if not board or len(board) < ROWS:
        return False
    col_0 = col_1idx - 1
    if col_0 < 0 or col_0 >= len(board[0]):
        return False
    cell = board[ROWS - 1][col_0]
    return cell == "B"


def col_will_be_at_row5_next(blocks: list[dict], col_1idx: int) -> bool:
    """
    Czy blok w tej kolumnie będzie zajmował wiersz 5 po JEDNYM kroku?
    Tak, gdy: direction="down" AND bottom_row >= 4
    (bottom_row=4 → po kroku bottom=5; bottom_row=5 → blok już tam jest, ale bouncing)
    """
    for b in blocks:
        if int(b.get("col", 0)) != col_1idx:
            continue
        direction = str(b.get("direction", "")).lower()
        bottom_row = int(b.get("bottom_row", 0))
        if direction == "down" and bottom_row >= 4:
            return True
    return False


def is_col_safe_now_and_next(board: list[list[str]], blocks: list[dict], col_1idx: int) -> bool:
    """
    Kolumna jest bezpieczna do wejścia/pozostania jeśli:
    - wiersz 5 jest teraz wolny
    - i nie będzie zajęty po następnym kroku
    """
    if col_occupied_at_row5(board, col_1idx):
        return False
    if col_will_be_at_row5_next(blocks, col_1idx):
        return False
    return True


# ---------------------------------------------------------------------------
# Algorytm decyzji
# ---------------------------------------------------------------------------

def decide(response: dict, robot_col: int) -> str:
    """
    Greedy: right → wait → left
    Sprawdza bezpieczeństwo każdego ruchu przed decyzją.
    """
    board = response.get("board", [])
    blocks = response.get("blocks", [])

    # Spróbuj iść w prawo
    if robot_col < GOAL_COL:
        next_col = robot_col + 1
        if is_col_safe_now_and_next(board, blocks, next_col):
            return "right"

    # Spróbuj czekać w bieżącej kolumnie
    if is_col_safe_now_and_next(board, blocks, robot_col):
        return "wait"

    # Ostateczność: cofnij się (sprawdź czy lewa kolumna jest bezpieczna)
    if robot_col > 1:
        left_col = robot_col - 1
        if is_col_safe_now_and_next(board, blocks, left_col):
            return "left"

    # Żaden ruch nie jest bezpieczny — czekaj (cykl bloków zmieni sytuację)
    log.warning("Żaden ruch nie jest bezpieczny — czekam mimo to")
    return "wait"


# ---------------------------------------------------------------------------
# Główna pętla
# ---------------------------------------------------------------------------

def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 3.3: %s — robot przez reaktor", TASK)
    log.info("=" * 60)

    resp = send_command("start")
    log.info("Format odpowiedzi: klucze=%s", list(resp.keys()))

    for step in range(MAX_STEPS):
        # Obsługa 409 — restart
        if resp.get("code") == 409:
            log.info("Restartuję grę po kolizji...")
            resp = send_command("start")
            continue

        # Sprawdź flagę
        flag = ai_devs.extract_flag(resp)
        if flag:
            log.info("Flaga: %s", flag)
            return True

        # Sprawdź reached_goal
        if resp.get("reached_goal"):
            log.info("Cel osiągnięty! Szukam flagi...")
            flag = ai_devs.extract_flag(resp)
            if flag:
                log.info("Flaga: %s", flag)
                return True
            # Wyślij jeszcze jeden ruch — może flaga pojawi się po ostatnim kroku
            resp = send_command("wait")
            flag = ai_devs.extract_flag(resp)
            if flag:
                log.info("Flaga: %s", flag)
                return True
            log.warning("reached_goal=True ale brak flagi: %s", resp)
            return False

        # Pobierz pozycję robota
        robot_col = get_robot_col(resp)
        board = resp.get("board", [])
        blocks = resp.get("blocks", [])

        if robot_col <= 0:
            log.error("Nie znaleziono robota. Restartuję...")
            resp = send_command("start")
            continue

        log_board(resp)
        log.info(
            "Krok %d | robot_col=%d | bloki=%d | prawa=%s (occ=%s, next=%s)",
            step + 1, robot_col, len(blocks),
            robot_col < GOAL_COL,
            col_occupied_at_row5(board, robot_col + 1) if robot_col < GOAL_COL else "N/A",
            col_will_be_at_row5_next(blocks, robot_col + 1) if robot_col < GOAL_COL else "N/A",
        )

        if robot_col >= GOAL_COL:
            log.info("Robot w kolumnie docelowej %d!", GOAL_COL)
            # Kontynuuj — flaga powinna przyjść w następnej odpowiedzi lub już jest
            flag = ai_devs.extract_flag(resp)
            if flag:
                log.info("Flaga: %s", flag)
                return True
            resp = send_command("wait")
            continue

        cmd = decide(resp, robot_col)
        log.info("Decyzja: %s", cmd)
        resp = send_command(cmd)

    log.warning("Nie udało się uzyskać flagi po %d krokach.", MAX_STEPS)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
