"""
AI Devs 4 - Tydzień 2, Zadanie 2: electricity

Solver for the 3x3 electrical grid puzzle.
Cell values 0-9 encode connector shapes (NOT simple bitmasks).

Connection map (derived from visual analysis of initial PNG):
  0: {T, R}          3: {R, B}         6: {B, L}         7: {T, L}
  1: {T, B}          4: {R, L}
  2: {T, R, B}       5: {R, B, L}      8: {T, B, L}      9: {T, R, L}

Rotation cycles (CW 90deg: T->R, R->B, B->L, L->T):
  L-shapes:    3 -> 6 -> 7 -> 0 -> 3
  Straights:   1 -> 4 -> 1
  T-junctions: 2 -> 5 -> 8 -> 9 -> 2

External connections:
  [2][0] LEFT  = power source
  [0][2] RIGHT = PWR6132PL
  [1][2] RIGHT = PWR1593PL
  [2][2] RIGHT = PWR7264PL
"""

import itertools
import logging
import re
import sys
import time

import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

TASK = "electricity"
VERIFY_URL = ai_devs.VERIFY_URL

# ============================================================================
# Connector shape encoding
# ============================================================================

CONNECTIONS = {
    0: frozenset({'T', 'R'}),
    1: frozenset({'T', 'B'}),
    2: frozenset({'T', 'R', 'B'}),
    3: frozenset({'R', 'B'}),
    4: frozenset({'R', 'L'}),
    5: frozenset({'R', 'B', 'L'}),
    6: frozenset({'B', 'L'}),
    7: frozenset({'T', 'L'}),
    8: frozenset({'T', 'B', 'L'}),
    9: frozenset({'T', 'R', 'L'}),
}

ROTATE_MAP = {0: 3, 3: 6, 6: 7, 7: 0, 1: 4, 4: 1, 2: 5, 5: 8, 8: 9, 9: 2}

OPPOSITE = {'T': 'B', 'B': 'T', 'L': 'R', 'R': 'L'}
NEIGHBOR_DELTA = {'T': (-1, 0), 'B': (1, 0), 'L': (0, -1), 'R': (0, 1)}

# External connections allowed in the solved state
EXTERNAL_CONNECTIONS = {
    (2, 0): {'L'},      # source
    (0, 2): {'R'},      # PWR6132PL
    (1, 2): {'R'},      # PWR1593PL
    (2, 2): {'R'},      # PWR7264PL
}


# ============================================================================
# Solver
# ============================================================================

def get_rotations(val: int) -> list[tuple[int, int]]:
    """Return list of (rotated_value, rotation_count) for all distinct rotations."""
    seen = []
    v = val
    for rot in range(4):
        if v in [s[0] for s in seen]:
            break
        seen.append((v, rot))
        v = ROTATE_MAP[v]
    return seen


def is_valid_circuit(grid: list[list[int]]) -> bool:
    """Check if grid forms a valid closed circuit with external connections."""
    rows, cols = 3, 3

    for i in range(rows):
        for j in range(cols):
            conns = CONNECTIONS[grid[i][j]]
            for d in conns:
                di, dj = NEIGHBOR_DELTA[d]
                ni, nj = i + di, j + dj

                if ni < 0 or ni >= rows or nj < 0 or nj >= cols:
                    ext = EXTERNAL_CONNECTIONS.get((i, j), set())
                    if d not in ext:
                        return False
                    continue

                neighbor_conns = CONNECTIONS[grid[ni][nj]]
                if OPPOSITE[d] not in neighbor_conns:
                    return False

    # Connectivity: all cells reachable from source [2][0]
    visited = set()
    stack = [(2, 0)]
    while stack:
        ci, cj = stack.pop()
        if (ci, cj) in visited:
            continue
        visited.add((ci, cj))
        for d in CONNECTIONS[grid[ci][cj]]:
            di, dj = NEIGHBOR_DELTA[d]
            ni, nj = ci + di, cj + dj
            if 0 <= ni < rows and 0 <= nj < cols and (ni, nj) not in visited:
                stack.append((ni, nj))

    return len(visited) == rows * cols


def solve_puzzle(initial_grid: list[list[int]]) -> list[int] | None:
    """Find rotation counts for each cell. Returns 9-element list or None."""
    cells = [initial_grid[i][j] for i in range(3) for j in range(3)]
    possible = [get_rotations(v) for v in cells]

    total = 1
    for p in possible:
        total *= len(p)
    log.info(f"Search space: {total} combinations")

    for combo in itertools.product(*possible):
        grid = [[combo[i * 3 + j][0] for j in range(3)] for i in range(3)]
        if is_valid_circuit(grid):
            rot_counts = [c[1] for c in combo]
            log.info(f"Solution found! Grid: {grid}, Rotations: {rot_counts}")
            return rot_counts

    return None


# ============================================================================
# API helpers
# ============================================================================

def fetch_current_state() -> list[list[int]]:
    url = ai_devs.data_url("electricity.json", ai_devs.API_KEY)
    log.info(f"Fetching state: {url}")
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    log.info(f"Current state: {data}")
    return data


def reset_puzzle():
    url = f"https://hub.ag3nts.org/data/{ai_devs.API_KEY}/electricity.png?reset=1"
    log.info("Resetting puzzle...")
    resp = requests.get(url, timeout=15)
    log.info(f"Reset status: {resp.status_code}")


def apply_rotation(position: str) -> dict:
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": TASK,
        "answer": {"rotate": position},
    }
    result = ai_devs.hub_post_with_retry(VERIFY_URL, payload)
    log.info(f"Rotate {position} -> code:{result.get('code')} message:{result.get('message')}")
    return result


def check_for_flag(result: dict) -> str | None:
    msg = str(result)
    if "FLG:" in msg:
        match = re.search(r"\{FLG:[^}]+\}", msg)
        if match:
            return match.group()
    return None


# ============================================================================
# Main
# ============================================================================

def main():
    if not ai_devs.API_KEY:
        log.error("Missing AIDEVS_API_KEY")
        sys.exit(1)

    log.info("=" * 60)
    log.info("Electricity Puzzle Solver")
    log.info("=" * 60)

    # Step 1: Reset
    reset_puzzle()
    time.sleep(2)

    # Step 2: Fetch state
    grid = fetch_current_state()
    time.sleep(1)

    # Step 3: Solve
    rotations = solve_puzzle(grid)
    if rotations is None:
        log.error("No solution found!")
        sys.exit(1)

    # Step 4: Apply rotations
    positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]
    flag = None

    for idx, rot_count in enumerate(rotations):
        if rot_count == 0:
            continue
        pos = positions[idx]
        for r in range(rot_count):
            time.sleep(1)
            result = apply_rotation(pos)
            flag = check_for_flag(result)
            if flag:
                print(f"\n{'='*60}")
                print(f"FLAG: {flag}")
                print(f"{'='*60}")
                return flag

    # Verify final state
    if not flag:
        log.info("All rotations applied, checking final state...")
        time.sleep(1)
        final = fetch_current_state()
        log.info(f"Final state: {final}")

    return flag


if __name__ == "__main__":
    result = main()
    if result:
        print(f"\nFinal result: {result}")
    else:
        print("\nNo flag captured.")
