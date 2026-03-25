"""
AI Devs 4 - moduł pomocniczy.
Wspólne funkcje do komunikacji z hubem i pomocnicze narzędzia.
"""
import csv
import io
import logging
import math
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

HUB_BASE = "https://hub.ag3nts.org"
VERIFY_URL = f"{HUB_BASE}/verify"
API_KEY = os.getenv("AIDEVS_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# ---------------------------------------------------------------------------
# Hub communication
# ---------------------------------------------------------------------------

def hub_post_with_retry(url: str, payload: dict, max_retries: int = 5) -> dict:
    """
    POST JSON na url z automatycznym retry.
    - HTTP 503: exponential backoff (5s, 10s, 20s, 40s, 80s)
    - HTTP 429: czyta Retry-After / X-RateLimit-Reset i czeka dokładnie tyle
    - Inne błędy HTTP: raise_for_status natychmiast
    - Błędy sieciowe: retry co 5s
    """
    for attempt in range(max_retries + 1):
        try:
            resp = requests.post(url, json=payload, timeout=30)
        except requests.RequestException as e:
            if attempt < max_retries:
                log.warning(f"[HUB] Błąd sieciowy: {e} — retry za 5s (próba {attempt + 1})")
                time.sleep(5)
                continue
            raise

        if resp.status_code == 503:
            if attempt >= max_retries:
                resp.raise_for_status()
            wait = 5 * (2 ** attempt)  # 5, 10, 20, 40, 80 s
            log.warning(f"[HUB] 503 — retry za {wait}s (próba {attempt + 1}/{max_retries})")
            time.sleep(wait)
            continue

        if resp.status_code == 429:
            reset = resp.headers.get("X-RateLimit-Reset")
            retry_after = resp.headers.get("Retry-After")
            if reset:
                wait = max(int(reset) - int(time.time()) + 1, 1)
            elif retry_after:
                wait = int(retry_after)
            else:
                wait = 10
            log.warning(f"[HUB] 429 rate limit — retry za {wait}s (próba {attempt + 1})")
            time.sleep(wait)
            continue

        resp.raise_for_status()
        return resp.json()

    raise RuntimeError(f"hub_post_with_retry: przekroczono {max_retries} prób dla {url}")


def send_answer(task: str, answer, api_key: str = API_KEY) -> dict:
    """Wysyła odpowiedź do Centrali i zwraca odpowiedź z flagą."""
    if not api_key:
        raise ValueError("Brak klucza API. Ustaw zmienną środowiskową AIDEVS_API_KEY.")
    payload = {"apikey": api_key, "task": task, "answer": answer}
    result = hub_post_with_retry(VERIFY_URL, payload)
    print(f"[HUB] Odpowiedź: {result}")
    return result


def data_url(filename: str, api_key: str = API_KEY) -> str:
    """Zwraca URL do pliku danych na hubie."""
    if not api_key:
        raise ValueError("Brak klucza API. Ustaw zmienną środowiskową AIDEVS_API_KEY.")
    return f"{HUB_BASE}/data/{api_key}/{filename}"


def fetch_json(url: str) -> dict | list:
    """Pobiera i parsuje JSON z podanego URL."""
    response = requests.get(url)
    response.raise_for_status()
    return response.json()


def fetch_csv(url: str) -> list[dict]:
    """Pobiera plik CSV i zwraca listę słowników (DictReader)."""
    response = requests.get(url)
    response.raise_for_status()
    reader = csv.DictReader(io.StringIO(response.text))
    return list(reader)


def post_api(endpoint: str, payload: dict) -> dict:
    """Wysyła POST z JSON body i zwraca odpowiedź jako słownik."""
    url = f"{HUB_BASE}{endpoint}"
    return hub_post_with_retry(url, payload)


# ---------------------------------------------------------------------------
# Geo helpers
# ---------------------------------------------------------------------------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Oblicza odległość w km między dwoma punktami na kuli ziemskiej."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def nearest_location(lat: float, lon: float, locations: list[dict],
                     lat_key: str = "lat", lon_key: str = "lon") -> tuple[dict, float]:
    """Zwraca (najbliższą lokalizację, odległość w km) z listy słowników."""
    best, best_dist = None, float("inf")
    for loc in locations:
        d = haversine_km(lat, lon, float(loc[lat_key]), float(loc[lon_key]))
        if d < best_dist:
            best_dist = d
            best = loc
    return best, best_dist


def geocode_city(city: str, country: str = "Poland") -> tuple[float, float]:
    """Geokoduje nazwę miasta przez Nominatim OSM. Zwraca (lat, lon)."""
    resp = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": f"{city}, {country}", "format": "json", "limit": 1},
        headers={"User-Agent": "ai_devs4"},
        timeout=10,
    )
    resp.raise_for_status()
    results = resp.json()
    if not results:
        raise ValueError(f"Nie znaleziono miasta: {city}")
    return float(results[0]["lat"]), float(results[0]["lon"])


def geocode_cities(cities: list[str], country: str = "Poland", delay: float = 0.3) -> dict[str, tuple[float, float]]:
    """Geokoduje listę miast, zwraca {city: (lat, lon)}. Respektuje rate limit Nominatim."""
    result = {}
    for city in cities:
        result[city] = geocode_city(city, country)
        time.sleep(delay)
    return result
