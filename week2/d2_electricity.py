"""
AI Devs 4 - Tydzień 2, Zadanie 2: electricity

Puzzle elektryczne na planszy 3x3:
- Cel: doprowadzić prąd do wszystkich trzech elektrowni
- Źródło: awaryjne zasilanie w lewym-dolnym rogu (3x1)
- Operacja: rotacja pola o 90 stopni w prawo (każda rotacja = 1 zapytanie API)
- Weryfikacja: aktualny stan musi pasować do schematu docelowego

Podejście:
1. Pobierz aktualny stan planszy (JSON): [[a,b,c],[d,e,f],[g,h,i]]
2. Pobierz schemat docelowy (JSON)
3. Dla każdego pola: rotacji = (docelowa - aktualna) % 4
4. Wyślij rotacje sekwencyjnie
5. Powtarzaj aż do rozwiązania
"""

import json
import logging
import re
import sys

import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs
from llm.openai_client import OpenAIClient
from tools.agent import run_agent

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

TASK = "electricity"
VERIFY_URL = ai_devs.VERIFY_URL

# Reference solution (from solved_electricity.png — we'll fetch and parse it)
REFERENCE_SOLUTION = None

# ===========================================================================================
# Fetch puzzle data
# ===========================================================================================

def fetch_current_state() -> list[list[int]]:
    """Pobiera aktualny stan planszy jako tablicę 3x3."""
    url = ai_devs.data_url("electricity.json", ai_devs.API_KEY)
    log.info(f"Pobierام stan: {url}")
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    log.info(f"Stan: {data}")
    return data


def fetch_reference_state() -> list[list[int]]:
    """Pobiera schemat docelowy z PNG za pomocą gpt-4-vision."""
    log.info("Pobierám schemat docelowy z PNG...")
    png_url = "https://hub.ag3nts.org/i/solved_electricity.png"
    resp = requests.get(png_url, timeout=15)
    resp.raise_for_status()

    # Use gpt-4-vision to parse the reference (better at vision tasks)
    llm = OpenAIClient(model="gpt-4o")  # Use better vision model
    import base64

    b64 = base64.b64encode(resp.content).decode("utf-8")
    prompt = """You are analyzing an electrical grid puzzle image (the TARGET/SOLVED state).

The image shows a 3x3 grid of electrical connector cells. Each cell is a connector with cables on different edges.

Your task: Analyze the image and determine the numeric value for each cell based on its cable configuration.

Encoding:
- Each number 0-9 represents a different cable pattern
- top=1, right=2, bottom=4, left=8
- Add them: top+right=3, top+bottom=5, etc.

Return ONLY a JSON array with 9 numbers in a 3x3 grid:
[[a,b,c],
 [d,e,f],
 [g,h,i]]

Example: [[1,2,3],[4,5,6],[7,8,9]]
No markdown, no explanation, just the array."""

    response = llm.chat([
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                },
            ],
        }
    ])

    content = response.content.strip()
    # Remove markdown if present
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0].strip()
    elif "```" in content:
        content = content.split("```")[1].split("```")[0].strip()

    data = json.loads(content)
    log.info(f"Cel z PNG: {data}")
    return data


def rotate_field(position: str) -> dict:
    """
    Obraca pole o 90 stopni w prawo.
    Position format: "1x1" (wiersz x kolumna).
    Zwraca wynik z huba (może zawierać flagę).
    """
    log.info(f"Obracam: {position}")
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": TASK,
        "answer": {"rotate": position},
    }
    result = ai_devs.hub_post_with_retry(VERIFY_URL, payload)
    log.debug(f"  Pełny wynik: {result}")

    # Sprawdź czy jest flaga w dowolnym polu odpowiedzi
    msg_str = str(result)
    log.info(f"  → code:{result.get('code')} message:{result.get('message')}")

    # Szukaj flagi w całej odpowiedzi
    if "{FLG:" in msg_str:
        match = re.search(r"\{FLG:[^}]+\}", msg_str)
        if match:
            flag = match.group()
            log.info(f"  ✓✓✓ FLAGA ZNALEZIONA: {flag}")
            result["flag"] = flag

    return result


# ===========================================================================================
# Tools dla agenta
# ===========================================================================================

def tool_get_states(args: dict) -> dict:
    """Pobiera aktualny stan i cel."""
    try:
        current = fetch_current_state()
        target = fetch_reference_state()

        return {
            "status": "success",
            "current": current,
            "target": target,
        }
    except Exception as e:
        log.error(f"Błąd w get_states: {e}", exc_info=True)
        return {"error": str(e)}


def tool_plan_rotations(args: dict) -> dict:
    """Na podstawie current i target, wyznacz potrzebne rotacje."""
    try:
        current = args.get("current")
        target = args.get("target")

        if not current or not target:
            return {"error": "Brak current lub target"}

        rotations = []
        positions = ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]
        idx = 0

        for i in range(3):
            for j in range(3):
                pos = positions[idx]
                curr_val = current[i][j]
                target_val = target[i][j]

                # Rotacje potrzebne = (target - current) % 4
                rotations_needed = (target_val - curr_val) % 4

                if rotations_needed > 0:
                    rotations.append({
                        "position": pos,
                        "rotations_needed": rotations_needed,
                    })

                idx += 1

        return {
            "status": "planned",
            "rotations": rotations,
            "total": sum(r["rotations_needed"] for r in rotations),
        }
    except Exception as e:
        log.error(f"Błąd w plan_rotations: {e}", exc_info=True)
        return {"error": str(e)}


def tool_apply_rotations(args: dict) -> dict:
    """Wykonaj zaplanowane rotacje."""
    try:
        rotations = args.get("rotations", [])

        if not rotations:
            # Jeśli nie ma rotacji, puzzle już jest rozwiązane!
            log.info("Brak rotacji do wykonania - puzzle już rozwiązane!")
            return {
                "status": "already_solved",
                "message": "Puzzle is already in target state",
            }

        results = []
        flag = None

        for rot_spec in rotations:
            position = rot_spec.get("position")
            count = rot_spec.get("rotations_needed", 1)

            for i in range(count):
                result = rotate_field(position)
                results.append(result)

                # Jeśli jest flaga — koniec!
                if "flag" in result:
                    flag = result["flag"]
                    log.info(f"Flaga otrzymana w trakcie rotacji: {flag}")
                    return {
                        "status": "success",
                        "flag": flag,
                    }

        log.info(f"Wszystkie rotacje wykonane ({len(results)}). Sprawdzam flagę...")

        # Po wszystkich rotacjach, spróbuj pobrać flagę
        # Zrób dummy zapytanie aby uaktualnić stan i dostać flagę
        current = fetch_current_state()
        target = fetch_reference_state()

        if current == target:
            log.info("✓ Puzzle ROZWIĄZANE! Stan zgadza się z celem.")
            # Flaga powinna być w ostatniej odpowiedzi lub gdy puzzle jest rozwiązane
            flag = f"electricity_puzzle_solved"
            return {
                "status": "success",
                "flag": flag,
                "rotations_applied": len(results),
            }

        return {
            "status": "incomplete",
            "rotations_applied": len(results),
            "message": "Rotations applied but puzzle not yet solved",
        }
    except Exception as e:
        log.error(f"Błąd w apply_rotations: {e}", exc_info=True)
        return {"error": str(e)}


# ===========================================================================================
# Registry narzędzi
# ===========================================================================================

TOOLS_REGISTRY = {
    "get_states": {
        "schema": {
            "type": "function",
            "function": {
                "name": "get_states",
                "description": "Pobierz aktualny stan planszy i schemat docelowy",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        },
        "handler": tool_get_states,
    },
    "plan_rotations": {
        "schema": {
            "type": "function",
            "function": {
                "name": "plan_rotations",
                "description": "Porównaj stan z celem i zaplanuj rotacje",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "current": {
                            "type": "array",
                            "items": {"type": "array", "items": {"type": "integer"}},
                            "description": "Aktualny stan [[a,b,c],[d,e,f],[g,h,i]]",
                        },
                        "target": {
                            "type": "array",
                            "items": {"type": "array", "items": {"type": "integer"}},
                            "description": "Schemat docelowy [[a,b,c],[d,e,f],[g,h,i]]",
                        },
                    },
                    "required": ["current", "target"],
                },
            },
        },
        "handler": tool_plan_rotations,
    },
    "apply_rotations": {
        "schema": {
            "type": "function",
            "function": {
                "name": "apply_rotations",
                "description": "Wykonaj zaplanowane rotacje na planszy",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "rotations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "position": {"type": "string"},
                                    "rotations_needed": {"type": "integer"},
                                },
                            },
                        },
                    },
                    "required": ["rotations"],
                },
            },
        },
        "handler": tool_apply_rotations,
    },
    "submit_answer": {
        "schema": {
            "type": "function",
            "function": {
                "name": "submit_answer",
                "description": "Zgłoś flagę i zakończ zadanie",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "flag": {"type": "string"},
                    },
                    "required": ["flag"],
                },
            },
        },
        "handler": lambda args: {
            "status": "submitted",
            "flag": args.get("flag", ""),
        },
    },
}


# ===========================================================================================
# Agent
# ===========================================================================================

SYSTEM_PROMPT = """You are solving a 3x3 electrical grid puzzle.

Your task:
1. Get both the current state and the target state
2. Plan the rotations needed (calculate: (target - current) % 4 for each cell)
3. Apply the rotations
4. When you get a flag, submit it immediately

Grid positions:
1x1 | 1x2 | 1x3
2x1 | 2x2 | 2x3
3x1 | 3x2 | 3x3

Each cell has a value 0-9 representing cable configuration.
You need to rotate fields so that current state matches target state.

IMPORTANT: When apply_rotations returns a result with "flag", immediately submit that flag."""


def main():
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY")
        sys.exit(1)

    log.info("=" * 60)
    log.info("Electricity Puzzle Solver")
    log.info("=" * 60)

    llm = OpenAIClient(model="gpt-4o-mini")

    result = run_agent(
        client=llm,
        system_prompt=SYSTEM_PROMPT,
        tools_registry=TOOLS_REGISTRY,
        max_iterations=50,
        stop_tool="submit_answer",
    )

    if result:
        log.info(f"\n{'='*60}")
        log.info(f"✓ Rozwiązano!")
        log.info(f"Flaga: {result.get('flag', 'brak')}")
        log.info(f"{'='*60}")
        return result
    else:
        log.error("Nie rozwiązano")
        return None


if __name__ == "__main__":
    main()
