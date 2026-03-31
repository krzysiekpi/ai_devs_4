"""
Tydzień 1, Dzień 2 – zadanie findhim
Podejście agentowe: LLM sam decyduje które narzędzia wywołać i w jakiej kolejności.
"""
import json
import logging
import sys

import ai_devs
from llm.openai_client import OpenAIClient
from tools.agent import run_agent
from tools.hub_tools import GET_PERSON_LOCATIONS, GET_ACCESS_LEVEL
from tools.submit_tools import make_submit_tool
from week1.d1_people import get_suspects

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)
# from llm.anthropic_client import AnthropicClient  # ← jedna linia żeby zmienić provider

# ---------------------------------------------------------------------------
# Narzędzia tego zadania
# ---------------------------------------------------------------------------

TOOLS_REGISTRY = {
    "get_person_locations": GET_PERSON_LOCATIONS,
    "get_access_level":     GET_ACCESS_LEVEL,
    "submit_answer": make_submit_tool(
        task="findhim",
        answer_properties={
            "name":         {"type": "string",  "description": "Imię podejrzanego"},
            "surname":      {"type": "string",  "description": "Nazwisko podejrzanego"},
            "access_level": {"type": "integer", "description": "Poziom dostępu"},
            "power_plant":  {"type": "string",  "description": "Kod elektrowni, np. PWR1234PL"},
        },
        required=["name", "surname", "access_level", "power_plant"],
        answer_mapper=lambda args: {
            "name": args["name"],
            "surname": args["surname"],
            "accessLevel": args["access_level"],
            "powerPlant": args["power_plant"],
        },
    ),
}

# ---------------------------------------------------------------------------
# Logika specyficzna dla zadania (obliczenia geo — nie należą do tools/)
# ---------------------------------------------------------------------------

def get_power_plants() -> list[dict]:
    raw = ai_devs.fetch_json(ai_devs.data_url("findhim_locations.json"))["power_plants"]
    coords = ai_devs.geocode_cities(list(raw.keys()))
    plants = [
        {"city": city, "code": info["code"], "lat": coords[city][0], "lon": coords[city][1]}
        for city, info in raw.items()
    ]
    log.info(f"Pobrano {len(plants)} elektrowni z koordynatami")
    return plants


def enrich_with_distances(suspects: list[dict], plants: list[dict]) -> list[dict]:
    """Oblicza programistycznie odległość każdego podejrzanego od najbliższej elektrowni."""
    enriched = []
    for suspect in suspects:
        locations = GET_PERSON_LOCATIONS["handler"](suspect) or []
        if not locations:
            log.warning(f"Brak lokalizacji dla {suspect.get('name')} {suspect.get('surname')} — pomijam")
            continue
        best_plant, best_dist = None, float("inf")
        for loc in locations:
            lat = float(loc.get("latitude", loc.get("lat", 0)))
            lon = float(loc.get("longitude", loc.get("lon", 0)))
            plant, dist = ai_devs.nearest_location(lat, lon, plants)
            if dist < best_dist:
                best_dist, best_plant = dist, plant
        if best_plant is None:
            log.warning(f"Nie znaleziono elektrowni dla {suspect.get('name')} — pomijam")
            continue
        enriched.append({
            **suspect,
            "closest_plant_code": best_plant["code"],
            "closest_plant_city": best_plant["city"],
            "distance_km": round(best_dist, 2),
        })
    enriched.sort(key=lambda x: x["distance_km"])
    return enriched


# ---------------------------------------------------------------------------
# Główna funkcja
# ---------------------------------------------------------------------------

def main():
    suspects = get_suspects()
    plants = get_power_plants()
    enriched = enrich_with_distances(suspects, plants)

    if not enriched:
        log.error("Brak podejrzanych po wzbogaceniu — przerywam")
        return False

    log.info("Odległości (posortowane):")
    for s in enriched:
        log.info(f"  {s['name']} {s['surname']}: {s['closest_plant_city']} ({s['closest_plant_code']}) — {s['distance_km']} km")

    closest = enriched[0]
    system_prompt = f"""Jesteś agentem śledczym. Masz jeden cel: zgłosić podejrzanego który był najbliżej elektrowni.

Dane posortowane według odległości od elektrowni:
{json.dumps(enriched, ensure_ascii=False, indent=2)}

PIERWSZA osoba ({closest['name']} {closest['surname']}, {closest['distance_km']} km) jest najbliżej.

Kroki:
1. Wywołaj get_access_level dla {closest['name']} {closest['surname']} z birth_year={closest['born']}.
2. Wywołaj submit_answer z wynikiem.

Jeśli submit_answer zwróci pole "error" — spróbuj z kolejną osobą z listy."""

    result = run_agent(
        client=OpenAIClient(),          # ← zmień na AnthropicClient() żeby użyć Claude
        system_prompt=system_prompt,
        tools_registry=TOOLS_REGISTRY,
    )
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi w odpowiedzi agenta: %s", result)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
