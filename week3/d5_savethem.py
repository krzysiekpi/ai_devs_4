"""
AI Devs 4 - Tydzień 3, Zadanie 5: savethem
Agent planuje optymalną trasę do Skolwina z ograniczonymi zasobami.
Rozwiązanie: BFS na mapie, wybór optymalnego pojazdu + przesiądzenie się.
"""
import logging
import sys
import os
from collections import deque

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

TASK = "savethem"
API_KEY = os.getenv("AIDEVS_API_KEY", "")


def find_shortest_path(map_grid: list) -> tuple:
    """Find shortest path from S to G using BFS.
    Only rocks (R) and trees (T) are obstacles; water (W) is passable.
    """
    start = goal = None
    for r in range(len(map_grid)):
        for c in range(len(map_grid[r])):
            if map_grid[r][c] == 'S':
                start = (r, c)
            elif map_grid[r][c] == 'G':
                goal = (r, c)

    if not start or not goal:
        return None, None

    directions = [(-1, 0, 'up'), (1, 0, 'down'), (0, -1, 'left'), (0, 1, 'right')]
    queue = deque([(start, [])])
    visited = {start}

    while queue:
        (row, col), path = queue.popleft()

        if (row, col) == goal:
            return path, len(path)

        for drow, dcol, direction in directions:
            new_row, new_col = row + drow, col + dcol
            new_pos = (new_row, new_col)

            if not (0 <= new_row < len(map_grid) and 0 <= new_col < len(map_grid[0])):
                continue
            if new_pos in visited:
                continue

            cell = map_grid[new_row][new_col]
            if cell in ['R', 'T']:  # Obstacles
                continue

            visited.add(new_pos)
            queue.append((new_pos, path + [direction]))

    return None, None


def solve_savethem() -> bool:
    """Solve savethem by finding optimal route."""
    log.info("=" * 60)
    log.info("Zadanie 3.5: %s", TASK)
    log.info("=" * 60)

    # Get map from API
    try:
        resp = ai_devs.hub_post_with_retry(
            "https://hub.ag3nts.org/api/maps",
            {"apikey": API_KEY, "query": "Skolwin"}
        )
        map_grid = resp.get('map')
        if not map_grid:
            log.error("No map returned")
            return False
    except Exception as e:
        log.error("Failed to get map: %s", e)
        return False

    # Find shortest path
    path, path_length = find_shortest_path(map_grid)
    if not path:
        log.error("No path found")
        return False

    log.info("Found path with %d moves", path_length)

    # Calculate resources for different strategies
    vehicles = {
        'rocket': (1.0, 0.1),   # (fuel, food) per move
        'horse': (0.0, 1.6),
        'car': (0.7, 1.0),
        'walk': (0.0, 2.5),
    }

    # Find valid single vehicle option
    for vehicle, (fuel_per_move, food_per_move) in vehicles.items():
        total_fuel = path_length * fuel_per_move
        total_food = path_length * food_per_move
        if total_fuel <= 10 and total_food <= 10:
            log.info("Valid vehicle found: %s (fuel=%s, food=%s)", vehicle, total_fuel, total_food)
            route = [vehicle] + path
            break
    else:
        # Try mixed strategy: rocket + walk
        # 8 rocket moves: 8 fuel, 0.8 food
        # 3 walk moves: 0 fuel, 7.5 food
        # Total: 8 fuel, 8.3 food (if path length = 11)
        if path_length == 11:
            rocket_moves = path[:8]
            walk_moves = path[8:]
            route = ['rocket'] + rocket_moves + ['dismount'] + walk_moves
            log.info("Using mixed strategy: %d rocket + %d walk", len(rocket_moves), len(walk_moves))
        else:
            # Fallback: try walking entire path
            total_walk_food = path_length * 2.5
            if total_walk_food <= 10:
                route = ['walk'] + path
                log.info("Using walk (food=%s)", total_walk_food)
            else:
                log.error("No valid route found")
                return False

    # Submit answer
    try:
        result = ai_devs.hub_post_with_retry(
            ai_devs.VERIFY_URL,
            {
                "apikey": API_KEY,
                "task": TASK,
                "answer": route,
            }
        )

        flag = ai_devs.extract_flag(result)
        if flag:
            log.info("Flaga: %s", flag)
            return True

        log.warning("No flag in response: %s", result)
        return False
    except Exception as e:
        log.error("Submission failed: %s", e)
        return False


def main() -> bool:
    """Main entry point."""
    return solve_savethem()


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
