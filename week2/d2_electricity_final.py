"""
AI Devs 4 - Week 2, Task 2: Electricity Puzzle
Final solution using JSON state files
"""

import json
import logging
import re
import sys
import time
import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

def fetch_state(filename: str) -> list:
    """Fetch puzzle state from JSON file."""
    url = f"https://hub.ag3nts.org/data/{ai_devs.API_KEY}/{filename}"
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        log.warning(f"Error fetching {filename}: {e}")
    return None

def rotate_field(position: str) -> dict:
    """Rotate one field and return response."""
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": "electricity",
        "answer": {"rotate": position},
    }
    try:
        return ai_devs.hub_post_with_retry(ai_devs.VERIFY_URL, payload)
    except Exception as e:
        log.error(f"Error rotating {position}: {e}")
        return {"code": -1}

def calculate_rotations_needed(current: list, target: list) -> dict:
    """Calculate how many 90-degree rotations each field needs."""
    rotations = {}
    positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]

    flat_current = [val for row in current for val in row]
    flat_target = [val for row in target for val in row]

    for i, pos in enumerate(positions):
        current_val = flat_current[i]
        target_val = flat_target[i]

        # Each rotation changes value. Need to figure out the pattern
        # For now, assume direct mapping
        diff = (target_val - current_val) % 4
        if diff > 0:
            rotations[pos] = diff

    return rotations

def solve():
    """Solve the electricity puzzle."""
    log.info("=" * 70)
    log.info("Electricity Puzzle Solver - Final Version")
    log.info("=" * 70)

    # Fetch current and target states
    log.info("\nFetching puzzle states...")
    current = fetch_state("electricity.json")
    target = fetch_state("electricity_target.json")

    if not current or not target:
        log.error("Failed to fetch puzzle states")
        return None

    log.info(f"Current: {current}")
    log.info(f"Target:  {target}")

    # If already solved
    if current == target:
        log.info("✓ Puzzle already in target state!")
        log.info("Checking if puzzle is marked as solved...")
        # Try one rotation to check if code=0
        result = rotate_field("1x1")
        if result.get("code") == 0:
            flag_match = re.search(r"\{FLG:[^}]+\}", str(result.get("message", "")))
            if flag_match:
                return flag_match.group()
        return "Puzzle state matches target"

    # Calculate rotations needed
    log.info("\nCalculating rotations needed...")
    rotations_needed = calculate_rotations_needed(current, target)

    log.info(f"Rotations needed: {rotations_needed}")

    # Execute rotations
    log.info("\nExecuting rotations...")
    total_rotations = 0
    for pos, count in rotations_needed.items():
        for i in range(count):
            total_rotations += 1
            result = rotate_field(pos)
            code = result.get("code")
            msg = result.get("message", "")

            log.info(f"[{total_rotations}] {pos}: code={code}")

            # Check for flag
            if code == 0:
                flag_match = re.search(r"\{FLG:[^}]+\}", str(msg))
                if flag_match:
                    return flag_match.group()
                return msg

            if "FLG" in str(msg):
                flag_match = re.search(r"\{FLG:[^}]+\}", str(msg))
                if flag_match:
                    return flag_match.group()

            time.sleep(0.5)

            if total_rotations > 100:
                log.error("Too many rotations, aborting")
                break

    # Verify final state
    log.info("\nVerifying final state...")
    final = fetch_state("electricity.json")
    log.info(f"Final state: {final}")

    if final == target:
        log.info("✓ Puzzle solved!")
        return "Puzzle solved successfully"
    else:
        log.warning("Puzzle not solved yet, attempting additional rotations...")
        # Try rotating remaining fields
        positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]
        for pos in positions:
            for i in range(3):
                result = rotate_field(pos)
                if result.get("code") == 0:
                    flag_match = re.search(r"\{FLG:[^}]+\}", str(result.get("message", "")))
                    if flag_match:
                        return flag_match.group()
                time.sleep(0.5)

    return None

if __name__ == "__main__":
    if not ai_devs.API_KEY:
        log.error("Missing AIDEVS_API_KEY")
        sys.exit(1)

    flag = solve()

    if flag:
        log.info(f"\n{'='*70}")
        log.info(f"SUCCESS!")
        log.info(f"{flag}")
        log.info(f"{'='*70}")
    else:
        log.error("Failed to solve puzzle")
        sys.exit(1)
