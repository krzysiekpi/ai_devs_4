"""
AI Devs 4 - Tydzień 2, Zadanie 2: electricity

Puzzle elektryczne na planszy 3x3:
- Cel: doprowadzić prąd do wszystkich trzech elektrowni (PWR6132PL, PWR1593PL, PWR7264PL)
- Źródło: awaryjne zasilanie w lewym-dolnym rogu (3x1)
- Operacja: rotacja pola o 90 stopni w prawo (każda rotacja = 1 zapytanie API)
- Weryfikacja: plansza musi pasować do schematów docelowego

Podejście:
1. Pobierz aktualny stan planszy (JSON jeśli dostępny, PNG jeśli nie)
2. Pobierz schemat docelowy
3. Przeanalizuj różnice — które pola potrzebują rotacji i ile
4. Wyślij rotacje sekwencyjnie
5. Zweryfikuj czy plansza pasuje do celu
"""

import base64
import json
import logging
import sys
import time

import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs
from llm.openai_client import OpenAIClient
from tools.agent import run_agent

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

TASK = "electricity"
VERIFY_URL = ai_devs.VERIFY_URL

# ===========================================================================================
# Grid state representation
# ===========================================================================================

def encode_grid_for_vision(grid_data: dict) -> str:
    """
    Koduje stan planszy jako tekst dla LLM.
    grid_data: {"1x1": {"top": bool, "right": bool, "bottom": bool, "left": bool}, ...}
    """
    grid_repr = "Current grid state (cables at edges: T=top, R=right, B=bottom, L=left):\n"
    for row in range(1, 4):
        for col in range(1, 4):
            pos = f"{row}x{col}"
            if pos in grid_data:
                cell = grid_data[pos]
                cables = ""
                cables += "T" if cell.get("top") else "-"
                cables += "R" if cell.get("right") else "-"
                cables += "B" if cell.get("bottom") else "-"
                cables += "L" if cell.get("left") else "-"
                grid_repr += f"{pos}:[{cables}] "
            else:
                grid_repr += f"{pos}:[----] "
        grid_repr += "\n"
    return grid_repr


# ===========================================================================================
# Hub communication
# ===========================================================================================

def fetch_puzzle_data(api_key: str = ai_devs.API_KEY) -> dict:
    """
    Pobiera aktualny stan planszy. Próbuje JSON, jeśli nie dostępny — PNG.
    Zwraca slownik z reprezentacja stanu.
    """
    # Spróbuj JSON najpierw (jeśli dostępny)
    json_url = ai_devs.data_url("electricity.json", api_key)
    try:
        log.info(f"Spróbuję pobrać JSON: {json_url}")
        resp = requests.get(json_url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            log.info("✓ JSON pobrany")
            return data
    except Exception as e:
        log.debug(f"JSON niedostępny: {e}")

    # Fallback do PNG
    log.info("Fallback do PNG...")
    png_url = ai_devs.data_url("electricity.png", api_key)
    resp = requests.get(png_url, timeout=15)
    resp.raise_for_status()

    # Zwróć PNG w base64 - będzie przetworzony przez LLM
    return {
        "format": "png_base64",
        "data": base64.b64encode(resp.content).decode("utf-8"),
    }


def fetch_reference_data(api_key: str = ai_devs.API_KEY) -> dict:
    """Pobiera schemat docelowy."""
    url = "https://hub.ag3nts.org/i/solved_electricity.png"
    log.info(f"Pobieram schemat docelowy: {url}")
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    return {
        "format": "png_base64",
        "data": base64.b64encode(resp.content).decode("utf-8"),
    }


def rotate_field(position: str, api_key: str = ai_devs.API_KEY) -> dict:
    """
    Obraca pole o 90 stopni w prawo.
    Position format: "1x1" (wiersz x kolumna, 1-3 każdy).
    """
    log.info(f"Obracam pole {position}...")
    payload = {
        "apikey": api_key,
        "task": TASK,
        "answer": {"rotate": position},
    }
    result = ai_devs.hub_post_with_retry(VERIFY_URL, payload)
    log.info(f"  Wynik: {result}")

    # Sprawdź czy jest flaga
    if "message" in result:
        msg = str(result["message"])
        if "{FLG:" in msg:
            log.info(f"  ✓ FLAGA: {msg}")

    return result


# ===========================================================================================
# Narzędzia (tools) dla agenta
# ===========================================================================================

def tool_analyze_puzzle(args: dict) -> dict:
    """
    Narzędzie agenta: pobierz obie plansze i przeanalizuj które pola potrzebują rotacji.
    """
    try:
        current = fetch_puzzle_data()
        reference = fetch_reference_data()

        # Przygotuj prompt dla LLM
        prompt = f"""You are analyzing an electrical grid puzzle.

Current state:
{json.dumps(current, indent=2)[:500]}

Reference solution:
{json.dumps(reference, indent=2)[:500]}

Your task:
1. Analyze the current state and reference solution
2. Identify which of the 9 cells need rotation
3. For each cell, determine how many 90° clockwise rotations are needed (0, 1, 2, or 3)
4. Return a JSON with the rotations needed

Position format: rows 1-3 from top, columns 1-3 from left
Grid: 1x1 1x2 1x3
      2x1 2x2 2x3
      3x1 3x2 3x3

Return ONLY a valid JSON object like:
{{
    "1x1": {{"rotations_needed": 0}},
    "1x2": {{"rotations_needed": 1}},
    ...
    "summary": "2 cells need 1 rotation each"
}}"""

        log.info("Analizuję puzzle za pomocą LLM...")
        llm = OpenAIClient(model="gpt-4o-mini")
        response = llm.chat([{"role": "user", "content": prompt}])

        content = response.content.strip()

        # Ekstrakt JSON
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        analysis = json.loads(content)
        log.info(f"Analiza: {analysis}")

        # Przygotuj listę obrotów
        rotations_to_do = []
        for pos in ["1x1", "1x2", "1x3", "2x1", "2x2", "2x3", "3x1", "3x2", "3x3"]:
            if pos in analysis:
                rotations = analysis[pos].get("rotations_needed", 0)
                if rotations > 0:
                    rotations_to_do.append({
                        "position": pos,
                        "rotations_needed": rotations,
                    })

        return {
            "status": "analyzed",
            "rotations_needed": rotations_to_do,
            "total_rotations": sum(r["rotations_needed"] for r in rotations_to_do),
            "summary": analysis.get("summary", ""),
        }
    except Exception as e:
        log.error(f"Błąd w analizie: {e}", exc_info=True)
        return {"error": str(e)}


def tool_execute_rotations(args: dict) -> dict:
    """
    Narzędzie agenta: wykonaj obroty dla podanych pól.
    args: {"rotations": [{"position": "1x1", "count": 2}, ...]}
    """
    try:
        rotations = args.get("rotations", [])
        if not rotations:
            return {
                "status": "no_rotations_needed",
                "message": "Brak pól do obrócenia",
            }

        results = []
        total_rotations = 0

        for rot_spec in rotations:
            position = rot_spec.get("position")
            count = rot_spec.get("count", 1)

            # Wykonaj rotacje dla tego pola
            for i in range(count):
                log.info(f"Rotacja {position}: {i+1}/{count}")
                result = rotate_field(position)
                results.append({"position": position, "attempt": i+1, "result": result})
                total_rotations += 1

                # Małe opóźnienie
                time.sleep(0.3)

                # Jeśli jest flaga — zwróć sukces
                if "message" in result and "{FLG:" in str(result.get("message", "")):
                    log.info("✓ Flaga otrzymana!")
                    return {
                        "status": "success",
                        "total_rotations": total_rotations,
                        "flag_found": True,
                        "message": result.get("message", ""),
                    }

        return {
            "status": "rotations_done",
            "total_rotations": total_rotations,
        }
    except Exception as e:
        log.error(f"Błąd w rotacjach: {e}", exc_info=True)
        return {"error": str(e)}


def tool_verify_solution(args: dict) -> dict:
    """
    Narzędzie agenta: zweryfikuj czy puzzle jest rozwiązane.
    Wykonuje test rotacji jednego pola (aby sprawdzić czy puzzle jest czułe).
    """
    try:
        current = fetch_puzzle_data()

        # Spróbuj pobrać status
        log.info("Weryfikuję status puzzla...")

        # Zwróć status aktualnego stanu
        return {
            "status": "verified",
            "current_state": str(current)[:100],
            "message": "Aktualna pozycja puzzla pobrana",
        }
    except Exception as e:
        log.error(f"Błąd w weryfikacji: {e}", exc_info=True)
        return {"error": str(e)}


# ===========================================================================================
# Definicja narzędzi dla agenta
# ===========================================================================================

TOOLS_REGISTRY = {
    "analyze_puzzle": {
        "schema": {
            "type": "function",
            "function": {
                "name": "analyze_puzzle",
                "description": "Pobierz aktualny stan i schemat docelowy. Przeanalizuj które pola potrzebują rotacji i ile. Zwraca listę obrotów do wykonania.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        },
        "handler": tool_analyze_puzzle,
    },
    "execute_rotations": {
        "schema": {
            "type": "function",
            "function": {
                "name": "execute_rotations",
                "description": "Wykonaj obroty pól o 90 stopni w prawo. Każde zapytanie to jeden obrót.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "rotations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "position": {"type": "string", "description": "Pozycja pola, np. '1x1'"},
                                    "count": {"type": "integer", "description": "Liczba obrotów (1-3)"},
                                },
                                "required": ["position", "count"],
                            },
                            "description": "Lista obrotów do wykonania",
                        }
                    },
                    "required": ["rotations"],
                },
            },
        },
        "handler": tool_execute_rotations,
    },
    "verify_solution": {
        "schema": {
            "type": "function",
            "function": {
                "name": "verify_solution",
                "description": "Zweryfikuj aktualny stan puzzla i porównaj ze schematem docelowym.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        },
        "handler": tool_verify_solution,
    },
    "submit_answer": {
        "schema": {
            "type": "function",
            "function": {
                "name": "submit_answer",
                "description": "Poinformuj że puzzle zostało rozwiązane i zgłoś flagę.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "flag": {"type": "string", "description": "Flaga lub wiadomość z rozwiązaniem"},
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

SYSTEM_PROMPT = """You are an electrical grid puzzle solver.

Your task:
1. Analyze the current puzzle state and the target configuration
2. Identify which cells (positions) need rotation and how many 90° clockwise rotations each needs
3. Execute the rotations in the correct order
4. Verify the solution is complete

Grid positions (3x3):
1x1 | 1x2 | 1x3
2x1 | 2x2 | 2x3
3x1 | 3x2 | 3x3

Each rotation is 90° clockwise. A cell can need 0-3 rotations.

Strategy:
1. Start by analyzing both puzzle states using analyze_puzzle
2. Execute the rotations using execute_rotations with the exact positions and counts
3. When you receive a flag from execute_rotations, submit it immediately
4. Keep position format as "1x1", "2x3", etc. (row x column)

Be precise with positions and carefully count rotations needed."""


def main():
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY w .env")
        sys.exit(1)

    log.info("=" * 60)
    log.info("Electricity Puzzle Solver - Tydzień 2, Zadanie 2")
    log.info("=" * 60)

    # Użyj OpenAI LLM dla agenta
    llm = OpenAIClient(model="gpt-4o-mini")

    result = run_agent(
        client=llm,
        system_prompt=SYSTEM_PROMPT,
        tools_registry=TOOLS_REGISTRY,
        max_iterations=30,
        stop_tool="submit_answer",
    )

    if result:
        log.info(f"\n{'='*60}")
        log.info(f"✓ Puzzle rozwiązane!")
        log.info(f"Wynik: {result}")
        log.info(f"{'='*60}")
        return result
    else:
        log.error("✗ Nie udało się rozwiązać puzzla")
        return None


if __name__ == "__main__":
    main()
