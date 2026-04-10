"""
AI Devs 4 - Tydzień 5, Zadanie 1: radiomonitoring
Pipeline: start sesji → wielokrotne listen → analiza LLM → transmit raportu.

Strategia routingu danych:
- Transkrypcje tekstowe: zbierane bezpośrednio
- Załączniki JSON/text: dekodowane lokalnie z base64 → tekst → do LLM
- Obrazy: pomijane (zbyt kosztowne bez wyraźnych wskazówek)
- Nieznana binarka: próba dekodowania jako UTF-8, pominięcie jeśli błąd

Fragmenty zapisywane do _cache/fragments.json — ponowne uruchomienie
omija sesję nasłuchu i przechodzi prosto do analizy.
Usuń plik cache, żeby zebrać dane od nowa.
"""
import base64
import json
import logging
import sys
import time
from pathlib import Path

import ai_devs
from llm.anthropic_client import AnthropicClient
from llm.openai_client import OpenAIClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "radiomonitoring"
MAX_LISTEN_CALLS = 60
CACHE_PATH = Path(__file__).parent / "_cache" / "fragments.json"

_vision_client: AnthropicClient | None = None


def describe_image(b64_data: str, ext: str) -> str:
    """Ask Claude to describe image content relevant to radio intelligence."""
    global _vision_client
    if _vision_client is None:
        _vision_client = AnthropicClient()

    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": f"image/{ext}",
                        "data": b64_data,
                    },
                },
                {
                    "type": "text",
                    "text": (
                        "Opisz dokładnie zawartość tego obrazu. "
                        "Przepisz CAŁY widoczny tekst dosłownie. "
                        "Zwróć szczególną uwagę na wszelkie liczby, nazwy miast, "
                        "numery telefonów, dane o magazynach i infrastrukturze. "
                        "Odpowiedz po polsku."
                    ),
                },
            ],
        }
    ]

    response = _vision_client.chat(messages=messages, model="claude-opus-4-6")
    return response.content or "(brak opisu)"


def listen_session() -> list[str]:
    """Start session and collect all captured signals. Returns list of text fragments."""
    log.info("Startuję sesję nasłuchu...")
    resp = ai_devs.send_answer(TASK, {"action": "start"})
    log.info("Start: code=%s message=%s", resp.get("code"), resp.get("message"))

    fragments = []

    for call_count in range(1, MAX_LISTEN_CALLS + 1):
        log.info("Nasłuch #%d...", call_count)
        resp = ai_devs.send_answer(TASK, {"action": "listen"})
        code = resp.get("code", 0)
        message = resp.get("message", "")
        log.info("  code=%s message=%s", code, message[:120])

        # Session ended or enough data collected
        if code != 100:
            log.info("Sesja zakończona (code=%s).", code)
            break

        # Handle text transcription
        if "transcription" in resp:
            text = resp["transcription"]
            log.info("  Transkrypcja: %s", text[:200])
            fragments.append(f"[TRANSCRIPTION]\n{text}")

        # Handle binary attachment
        elif "attachment" in resp:
            meta = resp.get("meta", "")
            filesize = resp.get("filesize", 0)
            attachment_b64 = resp["attachment"]
            log.info("  Attachment: meta=%s filesize=%d", meta, filesize)

            try:
                raw = base64.b64decode(attachment_b64)

                if "image/" in meta:
                    # Save image to cache dir for manual inspection
                    ext = meta.split("/")[-1]
                    img_count = sum(1 for f in fragments if f.startswith("[IMAGE"))
                    img_path = CACHE_PATH.parent / f"image_{img_count:02d}.{ext}"
                    img_path.parent.mkdir(parents=True, exist_ok=True)
                    img_path.write_bytes(raw)
                    log.info("  Zapisano obraz do: %s", img_path)
                    fragments.append(f"[IMAGE meta={meta} path={img_path}]\n(obraz zapisany do pliku)")
                    continue

                if "json" in meta or "text" in meta or "xml" in meta:
                    text = raw.decode("utf-8", errors="replace")
                    log.info("  Zdekodowany tekst: %s", text[:300])
                    fragments.append(f"[ATTACHMENT meta={meta}]\n{text}")
                else:
                    try:
                        text = raw.decode("utf-8")
                        log.info("  Zdekodowany unknown jako UTF-8: %s", text[:300])
                        fragments.append(f"[ATTACHMENT meta={meta}]\n{text}")
                    except UnicodeDecodeError:
                        log.info("  Pomijam binarny załącznik (%s, %d B).", meta, filesize)

            except Exception as exc:
                log.warning("  Błąd dekodowania załącznika: %s", exc)

        time.sleep(0.3)

    return fragments


def load_or_collect_fragments() -> list[str]:
    """Load fragments from cache, or run session and save to cache."""
    if CACHE_PATH.exists():
        log.info("Wczytuję fragmenty z cache: %s", CACHE_PATH)
        fragments = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        log.info("Załadowano %d fragmentów z cache.", len(fragments))
        return fragments

    fragments = listen_session()
    log.info("Zebrano %d fragmentów.", len(fragments))

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(fragments, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Zapisano fragmenty do cache: %s", CACHE_PATH)

    return fragments


def analyze_fragments(fragments: list[str]) -> dict:
    """Use LLM to extract city info from collected fragments."""
    client = OpenAIClient()

    combined = "\n\n---\n\n".join(fragments) if fragments else "(brak zebranych danych)"

    # Print all fragments for debugging
    log.info("=== WSZYSTKIE FRAGMENTY ===")
    for i, f in enumerate(fragments, 1):
        log.info("Fragment #%d: %s", i, f[:300])
    log.info("=== KONIEC FRAGMENTÓW ===")

    system_prompt = (
        "Jesteś analitykiem wywiadu. Analizujesz przechwycone materiały radiowe.\n"
        "Kryptonim 'Syjon' odnosi się do konkretnego miasta. Znajdź je w transkrypcjach.\n\n"
        "Wydobądź następujące dane:\n"
        "1. cityName — prawdziwa nazwa miasta zwanego 'Syjon'\n"
        "2. cityArea — powierzchnia tego miasta w km² zaokrąglona do 2 miejsc po przecinku "
        "(format: '12.34'; pole 'occupiedArea' w danych JSON)\n"
        "3. warehousesCount — liczba magazynów w tym mieście (liczba całkowita)\n"
        "4. phoneNumber — numer telefonu osoby kontaktowej z tego miasta (tylko cyfry)\n\n"
        "Szukaj w transkrypcjach wszelkich wzmianek o:\n"
        "- nazwie 'Syjon' lub powiązanych określeniach\n"
        "- magazynach (ilość, liczba)\n"
        "- numerach telefonów\n\n"
        "Odpowiedz TYLKO w formacie JSON (bez markdown):\n"
        '{"cityName": "...", "cityArea": "XX.XX", "warehousesCount": 123, "phoneNumber": "..."}'
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Zebrane materiały z nasłuchu:\n\n{combined}"},
    ]

    log.info("Analizuję %d fragmentów przez LLM (gpt-4o)...", len(fragments))
    response = client.chat(
        messages=messages,
        model="gpt-4o",
        response_format={"type": "json_object"},
    )

    content = response.content
    log.info("LLM odpowiedź: %s", content)
    return json.loads(content)


def transmit_report(city_info: dict) -> dict | None:
    """Send final report. Returns hub response dict or None on error."""
    transmit_payload = {
        "action": "transmit",
        "cityName": city_info["cityName"],
        "cityArea": city_info["cityArea"],
        "warehousesCount": city_info["warehousesCount"],
        "phoneNumber": city_info["phoneNumber"],
    }
    log.info("Wysyłam raport: %s", transmit_payload)

    try:
        result = ai_devs.send_answer(TASK, transmit_payload)
        log.info("Wynik: %s", result)
        return result
    except Exception as exc:
        log.error("Błąd transmisji: %s", exc)
        return None


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 5.1: %s", TASK)
    log.info("=" * 60)

    # Faza 1: Zbierz / wczytaj sygnały
    fragments = load_or_collect_fragments()

    if not fragments:
        log.warning("Brak zebranych danych — przerywam.")
        return False

    # Faza 2: Analiza LLM
    city_info = analyze_fragments(fragments)
    log.info("Dane miasta: %s", city_info)

    # Faza 3: Wyślij raport końcowy
    result = transmit_report(city_info)
    if result is None:
        return False

    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi w odpowiedzi: %s", result)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
