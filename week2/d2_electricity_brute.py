"""
AI Devs 4 - Electricity Puzzle Solver
Brute force approach: try rotating each field until we hit code=0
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

def rotate_field(position: str) -> dict:
    """Rotate one field."""
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": "electricity",
        "answer": {"rotate": position},
    }
    try:
        return ai_devs.hub_post_with_retry(ai_devs.VERIFY_URL, payload)
    except Exception as e:
        log.error(f"Error: {e}")
        return {"code": -1}

def solve():
    """Brute force rotate fields until code=0."""

    log.info("=" * 70)
    log.info("Electricity Puzzle Brute Force Solver")
    log.info("=" * 70 + "\n")

    positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]
    rotation_count = 0
    max_rotations = 200

    # Try rotating each field in cycles
    rotation_index = 0

    while rotation_count < max_rotations:
        pos = positions[rotation_index % 9]
        rotation_index += 1
        rotation_count += 1

        result = rotate_field(pos)
        code = result.get("code")
        msg = result.get("message", "")

        log.info(f"[{rotation_count:3d}] Rotate {pos}: code={code} msg={msg}")

        # SUCCESS: code=0 means puzzle is solved
        if code == 0:
            log.info(f"\n✓✓✓ PUZZLE SOLVED!")
            log.info(f"Code: {code}")
            log.info(f"Message: {msg}")

            # Extract flag
            flag_match = re.search(r"\{FLG:[^}]+\}", str(msg))
            if flag_match:
                flag = flag_match.group()
                log.info(f"\n{'='*70}")
                log.info(f"FLAG: {flag}")
                log.info(f"{'='*70}")
                return flag
            else:
                return msg

        # code=1: rotation accepted, continue
        if code != 1:
            log.warning(f"Unexpected code: {code}")

        time.sleep(0.5)

    log.error(f"Max rotations ({max_rotations}) reached without finding solution")
    return None

if __name__ == "__main__":
    if not ai_devs.API_KEY:
        log.error("Missing AIDEVS_API_KEY")
        sys.exit(1)

    result = solve()

    if result and "FLG" in str(result):
        log.info(f"\n✓ SUCCESS: {result}")
        sys.exit(0)
    else:
        log.error(f"\n✗ FAILED: {result}")
        sys.exit(1)
