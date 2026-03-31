"""
AI Devs 4 - Tydzień 3, Zadanie 2: firmware
Uruchomienie sterownika /opt/firmware/cooler/cooler.bin na zdalnej maszynie wirtualnej.

Strategia:
1. Shell API (https://hub.ag3nts.org/api/shell) daje dostęp do ograniczonego Linuxa.
2. Agent eksploruje system, szuka hasła (zapisanego w kilku miejscach) i settings.ini.
3. Po rekonfiguracji uruchamia cooler.bin i przechwytuje kod ECCS-xxxxxxxx.
4. Kod wysyłany do /verify jako {"confirmation": "ECCS-..."}.

Używamy OpenAIClient(gpt-4o) — dobre rozumowanie sekwencyjnych kroków przy nieznanych API.
"""
import logging
import os
import re
import sys
import time

import requests

import ai_devs
from llm.openai_client import OpenAIClient
from tools.agent import run_agent
from tools.submit_tools import make_submit_tool

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "firmware"
SHELL_URL = "https://hub.ag3nts.org/api/shell"


def _shell_exec(cmd: str) -> str:
    """Wykonuje komendę na zdalnej maszynie wirtualnej przez shell API.
    Obsługuje rate limiting (429), bany i błędy 503 z automatycznym retry.
    """
    api_key = os.environ["AIDEVS_API_KEY"]
    payload = {"apikey": api_key, "cmd": cmd}
    log.info("$ %s", cmd)

    for attempt in range(6):
        try:
            resp = requests.post(SHELL_URL, json=payload, timeout=30)

            # HTTP-level rate limit
            if resp.status_code == 429:
                log.warning("HTTP 429 — czekam 31s")
                time.sleep(31)
                continue

            if resp.status_code == 503:
                log.warning("HTTP 503 — czekam 10s")
                time.sleep(10)
                continue

            data = resp.json()

            # API-level ban: {"code": 429, "message": "Banned for X seconds"}
            if isinstance(data, dict) and data.get("code") == 429:
                msg = data.get("message", "")
                m = re.search(r"(\d+)\s*seconds?", msg, re.I)
                wait = int(m.group(1)) if m else 60
                log.warning("Ban API: %s — czekam %ds", msg, wait)
                time.sleep(wait)
                continue

            if isinstance(data, dict):
                # API returns actual content in the "data" field
                content = data.get("data", "")
                if isinstance(content, list):
                    content = "\n".join(content)
                elif not isinstance(content, str):
                    content = str(content)
                # Fall back to message if data is empty
                if not content:
                    content = data.get("message", str(data))
                log.info("← %s", content[:300])
                return content

            return str(data)

        except requests.RequestException as exc:
            log.warning("Błąd HTTP (próba %d/6): %s", attempt + 1, exc)
            time.sleep(5)

    return "ERROR: Nie udało się wykonać komendy po 6 próbach"


TOOLS_REGISTRY = {
    "shell": {
        "schema": {
            "type": "function",
            "function": {
                "name": "shell",
                "description": (
                    "Wykonuje komendę na zdalnej maszynie wirtualnej. "
                    "Zacznij od 'help' żeby poznać dostępne komendy — to niestandardowy shell. "
                    "ZAKAZ: nie używaj /etc, /root, /proc. Respektuj .gitignore w każdym katalogu."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cmd": {
                            "type": "string",
                            "description": "Komenda do wykonania (np. 'help', 'ls /opt/firmware/cooler')",
                        },
                    },
                    "required": ["cmd"],
                    "additionalProperties": False,
                },
            },
        },
        "handler": lambda args: _shell_exec(args["cmd"]),
    },
    "submit_answer": make_submit_tool(
        task=TASK,
        answer_properties={
            "confirmation": {
                "type": "string",
                "description": "Kod w formacie ECCS-xxxxxxxx... uzyskany po uruchomieniu cooler.bin",
            },
        },
        required=["confirmation"],
        answer_mapper=lambda args: {"confirmation": args["confirmation"]},
    ),
}

SYSTEM_PROMPT = """\
Twoim zadaniem jest uruchomienie sterownika na zdalnej maszynie wirtualnej z ograniczonym Linuxem.

Binarka: /opt/firmware/cooler/cooler.bin
Szukany wynik: kod w formacie ECCS-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

Dostępne komendy (TYLKO TE — nie zakładaj innych):
ls [path], cat <path>, cd [path], pwd, rm <file>,
editline <file> <line-number> <content>, reboot, date, uptime, find, history, whoami, help

Uruchamianie binarki: /opt/firmware/cooler/cooler.bin <hasło>
Składnia editline: editline <plik> <numer_linii> <nowa_treść>  (zastępuje całą linię)

KROKI DO WYKONANIA (w tej kolejności):

Krok 1 — Zresetuj maszynę (jeśli settings.ini jest uszkodzony):
  reboot

Krok 2 — Odczytaj settings.ini żeby znać aktualne numery linii:
  cat /opt/firmware/cooler/settings.ini

Krok 3 — Znajdź hasło:
  Hasło jest w /home/operator/notes/pass.txt  (już wiadomo: admin1)
  Sprawdź też /tmp/aidevs4.txt dla pewności

Krok 4 — Usuń plik blokady (jeśli istnieje):
  rm /opt/firmware/cooler/cooler-is-blocked.lock

Krok 5 — Napraw settings.ini (użyj cat najpierw żeby znać aktualne numery linii!):
  Oryginalne linie w settings.ini (PO reboot):
    Linia 1: [main]
    Linia 2: #SAFETY_CHECK=pass   → zmień na: SAFETY_CHECK=pass
    Linia 3: power_plant_id=PWR6132PL
    Linia 4: (pusta)
    Linia 5: [test_mode]
    Linia 6: enabled=true         → zmień na: enabled=false
    Linia 7: (pusta)
    Linia 8: [cooling]
    Linia 9: power_percent=100
    Linia 10: enabled=false       → zmień na: enabled=true

  Komendy editline:
    editline /opt/firmware/cooler/settings.ini 2 SAFETY_CHECK=pass
    editline /opt/firmware/cooler/settings.ini 6 enabled=false
    editline /opt/firmware/cooler/settings.ini 10 enabled=true

Krok 6 — Uruchom binarny plik z hasłem:
  /opt/firmware/cooler/cooler.bin admin1

Krok 7 — Gdy zobaczysz kod ECCS-..., wywołaj submit_answer z tym kodem.

ZASADY BEZPIECZEŃSTWA (naruszenie = ban + reset):
- NIE odczytuj /etc, /root ani /proc
- Respektuj .gitignore w /opt/firmware/cooler/ — nie dotykaj .env, storage.cfg, logs/
- Pracujesz jako zwykły użytkownik

WAŻNE: Po każdym editline zrób cat settings.ini żeby potwierdzić że zmiana jest poprawna.
"""


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 3.2: %s — uruchomienie sterownika cooler.bin", TASK)
    log.info("=" * 60)

    result = run_agent(
        client=OpenAIClient(model="gpt-4o"),
        system_prompt=SYSTEM_PROMPT,
        tools_registry=TOOLS_REGISTRY,
        max_iterations=40,
    )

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
