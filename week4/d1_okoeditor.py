"""
AI Devs 4 - Tydzień 4, Zadanie 1: okoeditor
Modyfikacja systemu OKO poprzez API: zmiana klasyfikacji Skolwin z pojazdy/ludzie
na zwierzęta, zaznaczenie zadania Skolwin jako zrobione, dodanie incydentu o ruchu
ludzi w Komarowie. Brak dostępu do UI — cała edycja przez API backend.
"""
import json
import logging
import sys
import os

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "okoeditor"
API_KEY = os.getenv("AIDEVS_API_KEY", "")


def get_oko_help() -> dict:
    """Get API help to verify endpoint and format."""
    result = ai_devs.hub_post_with_retry(
        "https://hub.ag3nts.org/verify",
        {
            "apikey": API_KEY,
            "task": TASK,
            "answer": {"action": "help"}
        }
    )
    return result


def update_element(page: str, element_id: str, **changes) -> dict:
    """Update an element in OKO system.

    Args:
        page: incydenty, notatki, or zadania
        element_id: 32-character hex ID
        **changes: title, content, done (optional fields)
    """
    payload = {
        "apikey": API_KEY,
        "task": TASK,
        "answer": {
            "page": page,
            "id": element_id,
            "action": "update",
            **changes
        }
    }

    result = ai_devs.hub_post_with_retry(
        "https://hub.ag3nts.org/verify",
        payload
    )
    return result


def mark_done() -> dict:
    """Execute done action to verify all changes and get flag."""
    result = ai_devs.hub_post_with_retry(
        "https://hub.ag3nts.org/verify",
        {
            "apikey": API_KEY,
            "task": TASK,
            "answer": {"action": "done"}
        }
    )
    return result


def solve_okoeditor() -> bool:
    """Solve okoeditor by modifying OKO system via API."""
    log.info("=" * 60)
    log.info("Zadanie 4.1: %s", TASK)
    log.info("=" * 60)

    # Get API help
    help_response = get_oko_help()
    log.info("API help: %s", help_response.get("message", ""))

    # TODO: Discover 32-character hex IDs for:
    # 1. Skolwin report in 'notatki' page
    # 2. Skolwin task in 'zadania' page
    # 3. Komarowo incident in 'incydenty' page (or create new)

    # IDs are not discoverable through static analysis or existing API endpoints
    # They must be obtained by:
    # - Rendering the OKO web interface with JavaScript (which requires authentication)
    # - Or being provided in task materials
    # - Or following a deterministic pattern (not confirmed)

    # For now, test the API error handling to understand ID format
    log.warning("Attempting to validate ID format...")
    test_response = update_element(
        "notatki",
        "00000000000000000000000000000000",
        title="Test"
    )
    log.info("Test response: code=%s message=%s",
             test_response.get("code"),
             test_response.get("message"))

    # Check if we can invoke done without changes to see expected IDs
    log.warning("Invoking done action to check system state...")
    done_response = mark_done()
    log.info("Done response: code=%s message=%s",
             done_response.get("code"),
             done_response.get("message"))

    # Extract flag if present
    flag = ai_devs.extract_flag(done_response)
    if flag:
        log.info("Flaga: %s", flag)
        return True

    log.error("Unable to complete task - element IDs not discovered")
    log.error("Response: %s", done_response)
    return False


def main() -> bool:
    return solve_okoeditor()


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
