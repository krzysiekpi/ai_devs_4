"""
AI Devs 4 - Tydzień 4, Zadanie 2: windpower
Harmonogram turbiny wiatrowej w oknie 40 sekund.

API: action=get (param: weather/turbinecheck/powerplantcheck) → async getResult
     code=11: brak wyniku, code=12: wynik gotowy
Storm cutoff: 14 m/s → pitch=90, mode=idle
Produkcja: pitch=0, mode=production w najlepszym slocie 4-14 m/s
unlockCodeGenerator(startDate, startHour, windMs, pitchAngle) → async getResult
  - nie zwraca date/hour w odpowiedzi → dopasowanie po kolejności FIFO
Pipeline: start → queue×3 → drain×3 → queue unlockCodes×N → drain×N → config → turbinecheck → done
"""
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "windpower"
VERIFY_URL = "https://hub.ag3nts.org/verify"
API_KEY = ai_devs.API_KEY
STORM_CUTOFF_MS = 14
MIN_WIND_MS = 4


def call(answer: dict) -> dict:
    # Nie używamy hub_post_with_retry — windpower zwraca HTTP 400 dla code=11
    # (kolejka pusta), co raise_for_status() traktowałby jako błąd sieciowy.
    r = requests.post(
        VERIFY_URL,
        json={"apikey": API_KEY, "task": TASK, "answer": answer},
        timeout=30,
    )
    return r.json()


def drain_results(expected: int, timeout: float = 28.0) -> list[dict]:
    """Poll getResult until `expected` results (code=12) collected."""
    results = []
    deadline = time.time() + timeout
    while len(results) < expected and time.time() < deadline:
        r = call({"action": "getResult"})
        if r.get("code") == 12:
            results.append(r)
            log.info("getResult [%d/%d] src=%s",
                     len(results), expected, r.get("sourceFunction", "?"))
        else:
            time.sleep(0.4)
    return results


def norm(ts: str) -> tuple[str, str]:
    """Zwraca (date, 'HH:00:00') z datetime string."""
    ts = str(ts)
    sep = "T" if "T" in ts else " "
    date_p, time_p = (ts.split(sep, 1) if sep in ts else (ts, "00:00:00"))
    hour = time_p.split(":")[0].zfill(2)
    return date_p, f"{hour}:00:00"


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 4.2: %s  (limit: 40s)", TASK)
    log.info("=" * 60)
    t0 = time.time()

    # 1. Start
    sr = call({"action": "start"})
    log.info("Start: %s timeout=%s", sr.get("sessionStart"), sr.get("sessionTimeout"))

    # 2. Queue weather + turbinecheck + powerplantcheck równolegle
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(
            lambda p: call({"action": "get", "param": p}),
            ["weather", "turbinecheck", "powerplantcheck"],
        ))
    log.info("Queued 3 reports | %.1fs", time.time() - t0)

    # 3. Zbierz 3 wyniki (weather może przyjść po ~20s)
    raw = drain_results(expected=3, timeout=30.0)
    log.info("Got %d results | %.1fs", len(raw), time.time() - t0)

    data = {}
    for r in raw:
        src = (r.get("sourceFunction") or "").lower()
        data[src] = r

    # 4. Parsuj prognozę
    fc_data = data.get("weather", {})
    entries = fc_data.get("forecast") or []
    log.info("Forecast entries: %d", len(entries))

    storm_cfgs = []
    prod_cfgs = []
    for e in entries:
        wind = float(e.get("windMs") or 0)
        date_p, hour_p = norm(e.get("timestamp") or "")
        cfg = {"startDate": date_p, "startHour": hour_p, "windMs": wind}
        if wind > STORM_CUTOFF_MS:
            storm_cfgs.append({**cfg, "pitchAngle": 90, "turbineMode": "idle"})
        elif wind >= MIN_WIND_MS:
            prod_cfgs.append({**cfg, "pitchAngle": 0, "turbineMode": "production"})

    if not prod_cfgs:
        log.error("Brak slotów produkcji!")
        return False

    best_prod = max(prod_cfgs, key=lambda x: x["windMs"])
    all_cfgs = storm_cfgs + [best_prod]
    log.info("Storms: %d | Best prod: %s %.1fm/s | Total cfgs: %d",
             len(storm_cfgs), best_prod["startDate"], best_prod["windMs"], len(all_cfgs))
    log.info("Elapsed: %.1fs", time.time() - t0)

    # 5. Queue unlock codes KOLEJNO (dopasowanie FIFO po indeksie)
    for cfg in all_cfgs:
        call({
            "action": "unlockCodeGenerator",
            "startDate": cfg["startDate"],
            "startHour": cfg["startHour"],
            "windMs": cfg["windMs"],
            "pitchAngle": cfg["pitchAngle"],
        })
    log.info("Queued %d unlock codes | %.1fs", len(all_cfgs), time.time() - t0)

    # 6. Zbierz kody unlock (FIFO — dopasuj po indeksie)
    unlock_raw = drain_results(expected=len(all_cfgs), timeout=15.0)
    log.info("Got %d unlock codes | %.1fs", len(unlock_raw), time.time() - t0)

    unlock_codes = [r.get("unlockCode") or "" for r in unlock_raw]

    # 7. Zbuduj batch config
    batch = {}
    for i, cfg in enumerate(all_cfgs):
        key = f"{cfg['startDate']} {cfg['startHour']}"
        batch[key] = {
            "pitchAngle": cfg["pitchAngle"],
            "turbineMode": cfg["turbineMode"],
            "unlockCode": unlock_codes[i] if i < len(unlock_codes) else "",
        }
        log.info("Config %s → mode=%s pitch=%d code=%s",
                 key, cfg["turbineMode"], cfg["pitchAngle"],
                 (unlock_codes[i][:16] + "…") if i < len(unlock_codes) else "MISSING")

    # 8. Wyślij konfigurację
    cr = call({"action": "config", "configs": batch})
    log.info("Config: code=%s %s | %.1fs", cr.get("code"), cr.get("message"), time.time() - t0)

    # 9. turbinecheck przed done
    call({"action": "get", "param": "turbinecheck"})
    tc = drain_results(expected=1, timeout=10.0)
    log.info("Turbinecheck: %s | %.1fs",
             tc[0].get("message", "?") if tc else "TIMEOUT", time.time() - t0)

    # 10. done
    done_r = call({"action": "done"})
    log.info("Done: %s", done_r)

    flag = ai_devs.extract_flag(done_r)
    if flag:
        log.info("Flaga: %s", flag)
        return True

    log.warning("Brak flagi: %s", done_r)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
