"""
AI Devs 4 - Tydzień 2, Zadanie 3: failure

Analiza logów systemowych elektrowni i przygotowanie skondensowanej wersji.
Zadanie wymaga:
1. Pobrania pełnego pliku logów z elektrowni
2. Filtracji zdarzeń istotnych dla analizy awarii
3. Kompresji do max 1500 tokenów
4. Iteracyjnego wysyłania z feedback'iem techników
"""

import json
import logging
import re
import sys

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "failure"

# Systemy istotne dla elektrowni
CRITICAL_SYSTEMS = {
    "ECCS": "Emergency Core Cooling System",
    "PWR": "Power reactor",
    "WTANK": "Water tank / coolant",
    "PUMP": "Pompa",
    "THERM": "Termometr / temperatura",
    "COOL": "Chłodzenie",
    "GEN": "Generator",
    "VOLT": "Napięcie",
    "FREQ": "Częstotliwość",
    "RCP": "Reactor Coolant Pump",
    "SG": "Steam Generator",
    "TRIP": "Trip / wyłączenie",
    "ALARM": "Alarm",
    "FAULT": "Wada",
    "FAIL": "Awaria"
}

# Słowa kluczowe wskazujące na istotne zdarzenia
KEYWORDS = [
    "temperature", "temp", "cooling", "coolant", "pump", "pressure",
    "thermal", "overheat", "trip", "fault", "fail", "alarm",
    "critical", "emergency", "runaway", "surge", "ripple", "threshold",
    "threshold", "interlock", "reactor", "core", "water", "tank",
    "shutdown", "scram", "protection", "error"
]

# Patrny do ignoracji (szum w logach)
IGNORE_PATTERNS = [
    r"system check",
    r"heartbeat",
    r"test",
    r"debug",
    r"startup",
    r"normal operation"
]


def parse_log_line(line: str) -> dict | None:
    """Parsuje pojedynczą linię logu. Zwraca dict z timestamp, level, message."""
    # Format: [YYYY-MM-DD HH:MM:SS] [LEVEL] message...
    match = re.match(r'\[(\d{4}-\d{2}-\d{2})\s+(\d{1,2}):(\d{2}):(\d{2})\]\s*\[([A-Z]+)\]\s*(.*)', line.strip())
    if not match:
        return None

    date, hour, minute, second, level, message = match.groups()
    # Zero-padding godziny jest krytyczne dla poprawnego sortowania stringowego
    # bez tego "9:00" > "12:00" jako string → błędna kolejność chronologiczna
    time_str = f"{int(hour):02d}:{minute}"
    return {
        'date': date,
        'time': time_str,
        'timestamp': f"{date} {time_str}:{second}",
        'level': level,
        'message': message,
        'original': line.strip()
    }


def is_relevant_event(parsed: dict) -> bool:
    """Sprawdza czy zdarzenie jest istotne dla analizy awarii."""
    if not parsed:
        return False

    level = parsed['level']
    message = parsed['message'].lower()

    # Zawsze bierz CRIT i ERROR (ale ignoruj znane szumy)
    if level in ['CRIT', 'ERRO', 'ERROR']:
        for pattern in IGNORE_PATTERNS:
            if re.search(pattern, message, re.IGNORECASE):
                return False
        return True

    # WARN może być istotny jeśli zawiera słowa kluczowe lub systemy
    if level == 'WARN':
        # Sprawdź słowa kluczowe
        for keyword in KEYWORDS:
            if keyword in message:
                return True

        # Sprawdź nazwy systemów
        for sys_key in CRITICAL_SYSTEMS:
            if sys_key.lower() in message:
                return True

    return False


def compress_message(parsed: dict) -> str:
    """Tworzy skompresowaną linię logu."""
    return f"[{parsed['date']} {parsed['time']}] [{parsed['level']}] {parsed['message']}"


def fetch_logs() -> str:
    """Pobiera plik logów z huba."""
    url = ai_devs.data_url("failure.log")
    log.info(f"Pobieranie logów: {url}")
    return ai_devs.fetch_text(url)


def estimate_tokens(text: str) -> int:
    """Przybliżone szacowanie tokenów (bardziej konserwatywnie - 2.5 znaki = ~1 token)."""
    return len(text) // 2 + len(text) // 5  # ~40% više marża niż chars/4


def submit_logs(logs_text: str, iteration: int = 1) -> dict:
    """Wysyła skompresowane logi do weryfikacji."""
    tokens = estimate_tokens(logs_text)
    log.info(f"Wysyłanie {iteration}. iteracji: {len(logs_text)} znaków, ~{tokens} tokenów")
    result = ai_devs.send_answer(TASK, {"logs": logs_text})
    log.info(f"Odpowiedź: {json.dumps(result, indent=2)}")
    return result


def main():
    if not ai_devs.API_KEY:
        log.error("Missing AIDEVS_API_KEY")
        sys.exit(1)

    log.info("=" * 60)
    log.info("Failure Log Analyzer")
    log.info("=" * 60)

    # Krok 1: Pobierz logi
    log.info("\n[1/4] Pobieranie logów...")
    logs_content = fetch_logs()
    lines = logs_content.strip().split('\n')
    log.info(f"Pobrano {len(lines)} linii logów")

    # Krok 2: Parsuj i filtruj
    log.info("\n[2/4] Analiza i filtracja zdarzeń...")
    parsed_lines = []
    for line in lines:
        parsed = parse_log_line(line)
        if parsed and is_relevant_event(parsed):
            parsed_lines.append(parsed)

    log.info(f"Znaleziono {len(parsed_lines)} istotnych zdarzeń")

    if not parsed_lines:
        log.error("Brak istotnych zdarzeń!")
        return

    # Krok 3: Sortuj chronologicznie i kompresuj
    log.info("\n[3/4] Kompresja do limitu tokenów...")
    parsed_lines.sort(key=lambda x: (x['date'], x['time']))

    # Zaczynaj z najważniejszymi (CRIT > ERRO > WARN)
    critical = [x for x in parsed_lines if x['level'] == 'CRIT']
    errors = [x for x in parsed_lines if x['level'] in ['ERROR', 'ERRO']]
    warns = [x for x in parsed_lines if x['level'] == 'WARN']

    selected = critical + errors + warns

    # Kompresuj aż zmieści się w limicie - ale spamiętaj około 1300 tokenów dla pewności
    compressed_logs = []
    for parsed in selected:
        compressed = compress_message(parsed)
        compressed_logs.append(compressed)

        current_text = '\n'.join(compressed_logs)
        tokens = estimate_tokens(current_text)

        if tokens > 1350:  # Marża bezpieczeństwa
            # Cofnij ostatnią linię
            compressed_logs.pop()
            break

    final_logs = '\n'.join(compressed_logs)
    tokens = estimate_tokens(final_logs)

    log.info(f"Ostatecznie: {len(compressed_logs)} zdarzeń, {len(final_logs)} znaków, ~{tokens} tokenów")

    if tokens > 1500:
        log.warning(f"UWAGA: {tokens} tokenów > 1500 limit!")

    # Krok 4: Wyślij i czekaj na feedback
    log.info("\n[4/4] Wysyłanie do Centrali...")
    result = submit_logs(final_logs, iteration=1)

    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("\n%s\nFLAGA: %s\n%s", "=" * 60, flag, "=" * 60)
        return True

    # Jeśli brak flagi, sprawdź feedback
    feedback = result.get('message', '')
    log.info(f"Feedback: {feedback}")

    # Iteracyjnie poprawiaj na podstawie feedbacku
    if "brakuje" in feedback.lower() or "incomplete" in feedback.lower():
        log.info("\nIteracja 2: Dodawanie brakujących systemów...")

        all_warns = [x for x in parsed_lines if x['level'] == 'WARN']
        extended_logs = compressed_logs + [compress_message(x) for x in all_warns]
        extended_text = '\n'.join(extended_logs[:50])

        tokens = estimate_tokens(extended_text)
        while tokens > 1500 and extended_logs:
            extended_logs.pop()
            extended_text = '\n'.join(extended_logs)
            tokens = estimate_tokens(extended_text)

        log.info(f"Iteracja 2: {len(extended_logs)} zdarzeń, ~{tokens} tokenów")
        result = submit_logs(extended_text, iteration=2)

        flag = ai_devs.extract_flag(result)
        if flag:
            log.info("\n%s\nFLAGA: %s\n%s", "=" * 60, flag, "=" * 60)
            return True

    return False


if __name__ == "__main__":
    try:
        result = main()
        if result:
            log.info("Sukces: %s", result)
        else:
            log.warning("Brak flagi. Sprawdź logi dla szczegółów.")
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
