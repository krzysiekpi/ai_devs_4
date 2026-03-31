"""
AI Devs 4 - Tydzień 3, Zadanie 4: negotiations
Serwer narzędzi do wyszukiwania miast sprzedających komponenty do turbiny wiatrowej.

Strategia:
1. Załaduj 3 pliki CSV: cities.csv, items.csv, connections.csv
2. Uruchom Flask server z endpointem POST /api/search
3. Wyeksponuj przez ngrok (publiczny URL)
4. Zarejestruj narzędzie w Centrali (POST /verify z listą tools)
5. Czekaj — zewnętrzny agent Centrali woła nasze narzędzie, szuka miast z wszystkimi przedmiotami
6. Sprawdzaj wynik przez {"action": "check"}
7. Wyciągnij flagę

Narzędzie:
- Przyjmuje naturalny opis przedmiotu (po polsku) w polu "params"
- Robi keyword matching + LLM disambiguation na items.csv
- Zwraca listę miast (z connections.csv + cities.csv) ≤ 490 bajtów
"""
import logging
import os
import re
import sys
import threading
import time

import requests
from flask import Flask, jsonify, request as flask_request
from openai import OpenAI

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# Wycisz Flask access log
logging.getLogger("werkzeug").setLevel(logging.WARNING)

TASK = "negotiations"
PORT = 5004
BASE_DATA_URL = "https://hub.ag3nts.org/dane/s03e04_csv"

# ---------------------------------------------------------------------------
# Globalne dane (ładowane raz przy starcie)
# ---------------------------------------------------------------------------

_cities: dict[str, str] = {}          # code -> name
_items: list[tuple[str, str]] = []     # [(name, code), ...]
_connections: dict[str, list[str]] = {}  # itemCode -> [cityCode]

app = Flask(__name__)
_openai_client = OpenAI()  # używa OPENAI_API_KEY z .env


def load_data() -> None:
    """Ładuje wszystkie 3 pliki CSV z Centrali do pamięci."""
    global _cities, _items, _connections

    log.info("Ładowanie cities.csv...")
    cities_rows = ai_devs.fetch_csv(f"{BASE_DATA_URL}/cities.csv")
    _cities = {r["code"]: r["name"] for r in cities_rows}
    log.info("  → %d miast", len(_cities))

    log.info("Ładowanie items.csv...")
    items_rows = ai_devs.fetch_csv(f"{BASE_DATA_URL}/items.csv")
    _items = [(r["name"], r["code"]) for r in items_rows]
    log.info("  → %d przedmiotów", len(_items))

    log.info("Ładowanie connections.csv...")
    conn_rows = ai_devs.fetch_csv(f"{BASE_DATA_URL}/connections.csv")
    for r in conn_rows:
        _connections.setdefault(r["itemCode"], []).append(r["cityCode"])
    log.info("  → %d pozycji połączeń", len(_connections))


# ---------------------------------------------------------------------------
# Logika wyszukiwania
# ---------------------------------------------------------------------------

STOPWORDS_PL = {
    "i", "w", "z", "na", "do", "się", "nie", "po", "ze", "to", "jest",
    "mam", "potrzebuję", "potrzebuje", "chcę", "proszę", "mi", "nam", "dla",
    "o", "a", "e", "że", "czy", "jak", "gdy", "ten", "ta", "te", "tego",
    "tej", "który", "która", "które", "ma", "są", "był", "była", "być",
    "lub", "albo", "oraz", "przy", "przez", "nad", "pod", "przed",
    "potrzebny", "potrzebna", "potrzebne", "szukam", "szuka", "kupię",
    "kupic", "kupić", "daj", "dajcie", "potrzeba", "sztuk", "szt", "jeden",
    "jednego", "jeden", "chciałbym", "chciałabym", "możesz", "sprzedać",
    "sprzedasz", "masz", "czy", "mieć", "mają", "o", "że", "długości",
    "wartości", "o", "ohm", "wartość", "wartosci",
}


def _tokenize(text: str) -> set[str]:
    """Tokenizuje tekst: lowercase, usuwa interpunkcję, filtruje stopwords."""
    words = re.sub(r"[^a-ząćęłńóśźżA-ZĄĆĘŁŃÓŚŹŻ0-9./]", " ", text.lower()).split()
    return {w for w in words if w not in STOPWORDS_PL and len(w) >= 2}


def _keyword_candidates(query: str, top_n: int = 20) -> list[tuple[str, str]]:
    """Zwraca top N przedmiotów (name, code) z najwyższym pokryciem tokenów z query."""
    qwords = _tokenize(query)
    if not qwords:
        qwords = set(query.lower().split()[:5])

    # Numery (wartości, rozmiary) — kluczowe dla precyzji
    nums_q = {w for w in qwords if re.match(r"^\d", w)}

    scored = []
    for name, code in _items:
        iwords = _tokenize(name)
        inter = qwords & iwords
        if not inter:
            continue

        # Jaccard similarity
        score = len(inter) / max(len(qwords | iwords), 1)

        # Bonus: trafne dopasowanie liczb (wartości, rozmiary)
        nums_i = {w for w in iwords if re.match(r"^\d", w)}
        if nums_q:
            if nums_q & nums_i:
                score += 0.5  # bonus za dopasowanie liczby
            else:
                score -= 0.3  # kara za brak liczby gdy query ma liczbę

        scored.append((name, code, score))

    scored.sort(key=lambda x: -x[2])
    return [(name, code) for name, code, _ in scored[:top_n]]


def _llm_select(query: str, candidates: list[tuple[str, str]]) -> str | None:
    """Używa gpt-4o-mini do wyboru najlepiej pasującego kodu przedmiotu."""
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0][1]

    items_list = "\n".join(f"{code}: {name}" for name, code in candidates)
    prompt = (
        f'Zapytanie użytkownika: "{query}"\n\n'
        f"Lista dostępnych przedmiotów (kod: nazwa):\n{items_list}\n\n"
        f"Który KOD przedmiotu najlepiej pasuje do zapytania? "
        f"Odpowiedz TYLKO kodem (np. BWST28), bez żadnego dodatkowego tekstu."
    )

    try:
        resp = _openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=20,
            temperature=0,
        )
        code = resp.choices[0].message.content.strip().upper()
        all_codes = {c for _, c in candidates}
        if code in all_codes:
            return code
    except Exception as exc:
        log.warning("LLM select błąd: %s", exc)

    # Fallback: zwróć kandydata z najwyższym wynikiem
    return candidates[0][1]


def search_cities(query: str) -> str:
    """
    Główna funkcja wyszukiwania: natural language query → lista miast.
    Zwraca string ≤ 490 bajtów.
    """
    candidates = _keyword_candidates(query)
    log.info("  Kandydaci (%d): %s", len(candidates),
             [(name[:30], code) for name, code in candidates[:5]])

    if not candidates:
        return "Brak pasujących przedmiotów"

    item_code = _llm_select(query, candidates)
    if not item_code:
        return "Nie udało się dopasować przedmiotu"

    # Odszukaj nazwę wybranego przedmiotu
    item_name = next((n for n, c in _items if c == item_code), item_code)
    log.info("  Wybrany przedmiot: %s (%s)", item_name, item_code)

    city_codes = _connections.get(item_code, [])
    city_names = sorted(_cities[c] for c in city_codes if c in _cities)

    if not city_names:
        return f"Brak miast dla {item_name}"

    result = ", ".join(city_names)
    # Bezpieczne skrócenie do 490 bajtów (zakodowane w UTF-8)
    while len(result.encode("utf-8")) > 490:
        city_names = city_names[:-1]
        result = ", ".join(city_names) + "..."
    return result


# ---------------------------------------------------------------------------
# Flask endpoint
# ---------------------------------------------------------------------------

@app.route("/api/search", methods=["POST"])
def search_endpoint():
    data = flask_request.get_json(force=True, silent=True) or {}
    query = str(data.get("params", ""))[:300]

    if not query:
        return jsonify({"output": "Błąd: brak parametru params"})

    log.info("→ Zapytanie: %s", query)
    result = search_cities(query)
    output = result
    # Ensure ≥ 4 bytes
    if len(output.encode("utf-8")) < 4:
        output = "Brak"

    log.info("← Odpowiedź (%d B): %s", len(output.encode("utf-8")), output)
    return jsonify({"output": output})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "items": len(_items), "cities": len(_cities)})


# ---------------------------------------------------------------------------
# Główna logika: ngrok + submit + polling
# ---------------------------------------------------------------------------

def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 3.4: %s — wyszukiwarka miast dla agenta", TASK)
    log.info("=" * 60)

    # Załaduj dane
    load_data()

    # Uruchom Flask w tle
    flask_thread = threading.Thread(
        target=lambda: app.run(port=PORT, host="0.0.0.0", use_reloader=False),
        daemon=True,
    )
    flask_thread.start()
    time.sleep(1)
    log.info("Flask server: http://localhost:%d", PORT)

    # Sprawdź health
    try:
        r = requests.get(f"http://localhost:{PORT}/health", timeout=5)
        log.info("Health check: %s", r.json())
    except Exception as exc:
        log.error("Flask nie odpowiada: %s", exc)
        return False

    # Ngrok — używamy własnego binarki pyngrok (nie systemowej)
    try:
        from pyngrok import conf, ngrok

        # Wskaż pyngrok własną binarke (nie systemową — system może być stara wersja)
        pyngrok_ngrok = os.path.expanduser("~/.config/pyngrok/ngrok")
        if os.path.exists(pyngrok_ngrok):
            conf.get_default().ngrok_path = pyngrok_ngrok
            log.info("Używam pyngrok binary: %s", pyngrok_ngrok)

        ngrok_token = os.environ.get("NGROK_AUTH_TOKEN")
        if ngrok_token:
            log.info("Używam NGROK_AUTH_TOKEN z .env")
            conf.get_default().auth_token = ngrok_token

        tunnel = ngrok.connect(PORT, "http")
        public_url = tunnel.public_url
        log.info("Publiczny URL: %s", public_url)
    except Exception as exc:
        log.error("Błąd ngrok: %s", exc)
        log.error("Upewnij się, że pyngrok jest zainstalowany: pip install pyngrok")
        log.error("Opcjonalnie ustaw NGROK_AUTH_TOKEN w .env")
        return False

    tool_url = f"{public_url}/api/search"

    # Zarejestruj narzędzie w Centrali
    tools = [
        {
            "URL": tool_url,
            "description": (
                "Zwraca polskie miasta sprzedające dany przedmiot. "
                "W 'params' podaj opis przedmiotu po polsku "
                "(np. 'kabel Ethernet 10m', 'rezystor 1 kOhm', 'kondensator 100uF'). "
                "Odpowiedź: lista miast oddzielonych przecinkami."
            ),
        }
    ]

    log.info("Rejestruję narzędzia w Centrali...")
    log.info("  URL narzędzia: %s", tool_url)
    log.info("  Payload: %s", {"tools": tools})
    try:
        result = ai_devs.send_answer(TASK, {"tools": tools})
        log.info("Rejestracja: %s", result)
    except Exception as exc:
        # Loguj treść błędu HTTP jeśli dostępna
        resp_body = getattr(getattr(exc, "response", None), "text", None)
        log.error("Błąd rejestracji: %s | body: %s", exc, resp_body)
        return False

    # Czekaj na agenta + sprawdzaj wynik
    log.info("Czekam 60 sekund na agenta...")
    time.sleep(60)

    flag = None
    for attempt in range(18):
        log.info("Sprawdzam wynik (próba %d/18)...", attempt + 1)
        check_result = ai_devs.send_answer(TASK, {"action": "check"})
        log.info("  Check: %s", check_result)

        flag = ai_devs.extract_flag(check_result)
        if flag:
            break

        # Jeśli wynik zawiera informacje o ukończeniu
        msg = str(check_result.get("message", "")).lower()
        if "pending" in msg or "working" in msg or "czeka" in msg:
            log.info("  Agent jeszcze pracuje, czekam...")
        elif check_result.get("code") == 0 and not flag:
            log.info("  Code 0 ale brak flagi, sprawdzam ponownie...")

        time.sleep(15)

    try:
        from pyngrok import ngrok as _ngrok
        _ngrok.disconnect(public_url)
        log.info("ngrok rozłączony")
    except Exception:
        pass

    if flag:
        log.info("Flaga: %s", flag)
        return True

    log.warning("Nie udało się uzyskać flagi.")
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        log.info("Przerwano przez użytkownika")
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
