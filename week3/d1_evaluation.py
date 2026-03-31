"""
AI Devs 4 - Tydzień 3, Zadanie 1: evaluation
Wykrywanie anomalii w odczytach sensorów elektrowni (9 999 plików JSON).

Strategia — dwuetapowa, zoptymalizowana kosztowo:

  Etap 1 — programistyczny (ZERO tokenów LLM):
    • Sprawdź, czy aktywne pola sensora mieszczą się w dopuszczalnym zakresie
    • Sprawdź, czy pola nieaktywne są równe 0 (sensor nie powinien zwracać
      danych dla innego rodzaju pomiarów)
    Wynik: zbiór plików z przekłamanymi danymi pomiarowymi

  Etap 2 — LLM (tylko dla plików z POPRAWNYMI danymi):
    • Szukamy notatek, które fałszywie zgłaszają problem mimo OK danych
    • Kluczowa optymalizacja: 9 999 plików → tylko 2 032 UNIKALNYCH notatek
      → kilkanaście wywołań LLM zamiast tysięcy
    • Każde wywołanie to batch 150 notatek, JSON mode dla deterministycznego parsowania
    Wynik: zbiór plików z fałszywą notatką błędu

  Wynik końcowy = anomalie_programistyczne ∪ fałszywe_notatki_błędu
"""

import json
import logging
import re
import sys
from collections import defaultdict
from pathlib import Path

import ai_devs
from llm.openai_client import OpenAIClient
from tools.zip_tools import download_zip_json

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Stałe zadania ──────────────────────────────────────────────────────────────

TASK = "evaluation"
SENSORS_URL = "https://hub.ag3nts.org/dane/sensors.zip"
CACHE_FILE = Path(__file__).parent / "_cache" / "sensors.zip"
BATCH_SIZE = 150  # notatek na jedno wywołanie LLM

# Mapowanie nazwa_sensora → pole_pomiarowe
SENSOR_FIELD_MAP: dict[str, str] = {
    "temperature": "temperature_K",
    "pressure":    "pressure_bar",
    "water":       "water_level_meters",
    "voltage":     "voltage_supply_v",
    "humidity":    "humidity_percent",
}

# Dozwolone zakresy dla aktywnych pól (wartości włącznie)
VALID_RANGES: dict[str, tuple[float, float]] = {
    "temperature_K":      (553.0,   873.0),
    "pressure_bar":       (60.0,    160.0),
    "water_level_meters": (5.0,     15.0),
    "voltage_supply_v":   (229.0,   231.0),
    "humidity_percent":   (40.0,    80.0),
}

# ── Pobieranie danych ──────────────────────────────────────────────────────────


def load_sensors(force_download: bool = False) -> dict[str, dict]:
    """
    Pobiera sensors.zip (z cache jeśli istnieje) i zwraca {file_id: dane}.
    Cache zapisywany do week3/_cache/sensors.zip — nie trafi do repozytorium.
    """
    return download_zip_json(
        url=SENSORS_URL,
        cache_path=CACHE_FILE,
        force_download=force_download,
    )


# ── Detekcja programistyczna ───────────────────────────────────────────────────


def active_fields(sensor_type: str) -> frozenset[str]:
    """Zwraca zbiór pól, które powinny mieć wartość niezerową dla danego sensor_type."""
    parts = [s.strip().lower() for s in sensor_type.split("/")]
    return frozenset(SENSOR_FIELD_MAP[p] for p in parts if p in SENSOR_FIELD_MAP)


def programmatic_issues(data: dict) -> list[str]:
    """
    Sprawdza dane pomiarowe programistycznie.
    Zwraca listę opisów problemów — pusta lista oznacza brak anomalii.
    """
    active = active_fields(data.get("sensor_type", ""))
    issues: list[str] = []

    for field, (lo, hi) in VALID_RANGES.items():
        value = float(data.get(field, 0))
        if field in active:
            if not (lo <= value <= hi):
                issues.append(f"{field}={value} poza zakresem [{lo}–{hi}]")
        elif value != 0.0:
            issues.append(f"{field}={value} ≠ 0 (sensor nieaktywny)")

    return issues


# ── Klasyfikacja notatek przez LLM ────────────────────────────────────────────


_CLASSIFIER_SYSTEM = """\
You are a sensor operator note classifier for a nuclear power plant.

For each numbered note, decide whether the operator is REPORTING A PROBLEM
(anomaly, error, malfunction, instability, out-of-range reading, requires
inspection, submitted for review, etc.).

Respond with ONLY a JSON object with one key "problem_indices" whose value
is an array of 0-based integers of notes that report a problem.
Example: {"problem_indices": [2, 5, 11]}
If none report a problem: {"problem_indices": []}
"""


def classify_notes_batch(notes: list[str], client: OpenAIClient) -> set[int]:
    """
    Klasyfikuje batch notatek operatora.
    Zwraca zbiór indeksów (0-based) notatek zgłaszających problem.
    Używa JSON mode dla deterministycznego parsowania odpowiedzi.
    """
    numbered = "\n".join(f"{i}: {note}" for i, note in enumerate(notes))

    response = client.chat(
        messages=[
            {"role": "system", "content": _CLASSIFIER_SYSTEM},
            {"role": "user", "content": numbered},
        ],
        response_format={"type": "json_object"},
    )

    raw = (response.content or "").strip()
    log.debug(f"LLM response: {raw[:120]}")

    try:
        parsed = json.loads(raw)
        indices = parsed.get("problem_indices", [])
        # Akceptujemy int, float i string (np. "2") — LLM czasem zwraca stringi
        result = set()
        for i in indices:
            try:
                result.add(int(i))
            except (TypeError, ValueError):
                log.warning(f"Nieoczekiwany typ indeksu: {i!r}")
        return result
    except (json.JSONDecodeError, TypeError, ValueError):
        # Fallback: wyciągnij liczby z tekstu jeśli JSON mode zawiedzie
        log.warning(f"Błąd parsowania JSON z LLM: {raw[:200]}")
        found = re.findall(r"\d+", raw)
        return {int(n) for n in found} if found else set()


# ── Główna logika ──────────────────────────────────────────────────────────────


def main() -> bool:
    log.info("=" * 70)
    log.info("Zadanie 3.1: evaluation — detekcja anomalii sensorów elektrowni")
    log.info("=" * 70)

    # ── Krok 1: Załaduj dane ──────────────────────────────────────────────────
    sensors = load_sensors()

    # ── Krok 2: Detekcja programistyczna ─────────────────────────────────────
    log.info("\n[1/3] Detekcja programistyczna (zakres wartości + aktywność pól)...")

    programmatic_anomalies: set[str] = set()
    clean_files: dict[str, dict] = {}

    for file_id, data in sensors.items():
        issues = programmatic_issues(data)
        if issues:
            log.debug(f"  [{file_id}] {issues}")
            programmatic_anomalies.add(file_id)
        else:
            clean_files[file_id] = data

    log.info(f"  ✗ Anomalie programistyczne: {len(programmatic_anomalies):,}")
    log.info(f"  ✓ Pliki z czystymi danymi:  {len(clean_files):,}")

    # ── Krok 3: Weryfikacja notatek przez LLM (tylko czyste pliki) ────────────
    log.info("\n[2/3] Weryfikacja notatek przez LLM...")

    # Grupujemy po unikalnej notatce — kluczowa optymalizacja kosztowa
    note_to_ids: dict[str, list[str]] = defaultdict(list)
    for file_id, data in clean_files.items():
        note = data.get("operator_notes", "").strip()
        note_to_ids[note].append(file_id)

    unique_notes = list(note_to_ids.keys())
    total_batches = (len(unique_notes) + BATCH_SIZE - 1) // BATCH_SIZE
    log.info(
        f"  {len(unique_notes):,} unikalnych notatek / {len(clean_files):,} plików "
        f"→ {total_batches} wywołań LLM (batch={BATCH_SIZE})"
    )

    client = OpenAIClient()
    false_error_ids: set[str] = set()

    for batch_idx, batch_start in enumerate(range(0, len(unique_notes), BATCH_SIZE)):
        batch = unique_notes[batch_start : batch_start + BATCH_SIZE]
        log.info(
            f"  Batch {batch_idx + 1}/{total_batches} "
            f"({len(batch)} notatek, pliki: {sum(len(note_to_ids[n]) for n in batch)})..."
        )

        error_indices = classify_notes_batch(batch, client)

        for idx in error_indices:
            if 0 <= idx < len(batch):
                note = batch[idx]
                ids_for_note = note_to_ids[note]
                log.debug(
                    f"    Fałszywa notatka błędu [{len(ids_for_note)}x]: "
                    f"{note[:80]}..."
                )
                false_error_ids.update(ids_for_note)

    log.info(f"  ✗ Fałszywe notatki błędu: {len(false_error_ids):,} plików")

    # ── Krok 4: Łączymy wyniki ────────────────────────────────────────────────
    all_anomalies = sorted(programmatic_anomalies | false_error_ids)
    log.info(
        f"\n[3/3] Łączne anomalie: {len(all_anomalies):,} plików "
        f"({len(programmatic_anomalies):,} dane + {len(false_error_ids):,} notatki)"
    )

    # ── Krok 5: Wysyłamy do Centrali ─────────────────────────────────────────
    log.info(f"Wysyłam {len(all_anomalies)} identyfikatorów do Centrali...")
    answer = {"recheck": all_anomalies}

    response = ai_devs.send_answer(TASK, answer)
    log.info(f"Odpowiedź: {response}")

    flag = ai_devs.extract_flag(response)
    if flag:
        log.info("Sukces! Flaga: %s", flag)
        return True

    log.warning("Brak flagi. Sprawdź odpowiedź serwera.")
    return False


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        log.info("\nPrzerwano")
        sys.exit(1)
    except Exception as e:
        log.exception(f"Błąd krytyczny: {e}")
        sys.exit(1)
