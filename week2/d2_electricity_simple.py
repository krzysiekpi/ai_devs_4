"""
AI Devs 4 - Electricity Puzzle Solver v3
Simplified approach: systematic rotation until code=0 with flag
"""

import json
import logging
import re
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

def try_rotation(position: str) -> dict:
    """Try rotating one field and return the response."""
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": "electricity",
        "answer": {"rotate": position},
    }
    try:
        result = ai_devs.hub_post_with_retry(ai_devs.VERIFY_URL, payload)
        return result
    except Exception as e:
        log.error(f"Error rotating {position}: {e}")
        return {"code": -1, "message": str(e)}

def solve():
    """Systematically rotate each field until we get code=0 with flag."""

    positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]
    rotation_state = {pos: 0 for pos in positions}  # Track how many rotations per field
    total_attempts = 0
    max_attempts = 300

    log.info("="*60)
    log.info("Electricity Puzzle Solver - Systematic Approach")
    log.info("="*60)
    log.info(f"Strategy: Rotate each field systematically until flag found")
    log.info(f"Max attempts: {max_attempts}\n")

    while total_attempts < max_attempts:
        # Try rotating each field in sequence
        for pos in positions:
            if rotation_state[pos] < 3:  # Each field can be rotated 0-3 times
                total_attempts += 1

                result = try_rotation(pos)
                code = result.get("code")
                msg = result.get("message", "")

                log.info(f"[{total_attempts:3d}] {pos} (rotation #{rotation_state[pos]+1}): code={code}")

                # Check for flag in response
                if "FLG" in str(msg):
                    match = re.search(r"\{FLG:[^}]+\}", str(msg))
                    if match:
                        flag = match.group()
                        log.info(f"\n{'='*60}")
                        log.info(f"SUCCESS! Found flag in message:")
                        log.info(f"FLAG: {flag}")
                        log.info(f"{'='*60}")
                        return flag

                # code=0 means puzzle solved
                if code == 0:
                    log.info(f"✓✓✓ PUZZLE SOLVED! (code=0)")
                    flag_match = re.search(r"\{FLG:[^}]+\}", str(msg))
                    if flag_match:
                        flag = flag_match.group()
                        log.info(f"FLAG: {flag}")
                        return flag
                    else:
                        # No flag in message, but puzzle is solved
                        log.info(f"Message: {msg}")
                        return msg

                # code=1 means rotation accepted
                if code == 1:
                    rotation_state[pos] += 1
                    continue

                # code=2 or other = error
                if code == 2:
                    log.warning(f"Error response for {pos}: {msg}")
                    continue

                # Rate limit or other error
                if code == -9999:
                    log.warning(f"Rate limited, waiting 10s...")
                    time.sleep(10)
                    continue

                if total_attempts % 30 == 0:
                    log.info(f"  Progress: {rotation_state}")

                # Stop if we've tried all rotations for all fields
                if all(r == 3 for r in rotation_state.values()):
                    log.error("All rotations tried, puzzle not solved")
                    return None

    log.error(f"Max attempts ({max_attempts}) reached without solution")
    return None

if __name__ == "__main__":
    if not ai_devs.API_KEY:
        log.error("Missing AIDEVS_API_KEY")
        sys.exit(1)

    result = solve()

    if result:
        log.info(f"\nFinal result: {result}")
        sys.exit(0)
    else:
        log.error("\nFailed to solve puzzle")
        sys.exit(1)
