"""
Narzędzie do pobierania i parsowania archiwów ZIP zawierających pliki JSON.

Używane przez zadania pobierające dane w postaci paczki plików (np. sensors.zip).
Obsługuje lokalne cache aby uniknąć ponownego pobierania przy kolejnych uruchomieniach.

Użycie:
    from tools.zip_tools import download_zip_json

    data = download_zip_json(
        url="https://hub.ag3nts.org/dane/sensors.zip",
        cache_path=Path(__file__).parent / "_cache" / "sensors.zip",
    )
    # data = {"0001": {...}, "0002": {...}, ...}
"""
import io
import json
import logging
import zipfile
from pathlib import Path

import ai_devs

log = logging.getLogger(__name__)


def download_zip_json(
    url: str,
    cache_path: Path | None = None,
    force_download: bool = False,
) -> dict[str, dict]:
    """
    Pobiera ZIP z URL, rozpakowuje i parsuje wszystkie pliki .json.
    Zwraca słownik {stem_pliku: parsed_json}, np. {"0001": {...}, "9999": {...}}.

    Parametry:
        url            — URL archiwum ZIP
        cache_path     — opcjonalna ścieżka lokalnego cache (Path do pliku .zip)
                         jeśli plik istnieje i force_download=False, używa cache
        force_download — wymuś ponowne pobranie, ignorując cache
    """
    zip_bytes = _get_bytes(url, cache_path, force_download)
    return _parse_zip_json(zip_bytes)


def _get_bytes(url: str, cache_path: Path | None, force_download: bool) -> bytes:
    """Pobiera bajty ZIP z URL lub lokalnego cache."""
    if cache_path is not None:
        if not force_download and cache_path.exists():
            log.info("Używam cache: %s (%s B)", cache_path, f"{cache_path.stat().st_size:,}")
            return cache_path.read_bytes()

        # Pobieramy i zapisujemy cache
        log.info("Pobieranie %s...", url)
        data = ai_devs.fetch_bytes(url)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(data)
        log.info("Cache zapisany: %s (%s B)", cache_path, f"{len(data):,}")
        return data

    # Bez cache — pobieramy bezpośrednio
    log.info("Pobieranie %s (bez cache)...", url)
    return ai_devs.fetch_bytes(url)


def _parse_zip_json(zip_bytes: bytes) -> dict[str, dict]:
    """Rozpakowuje ZIP z bajtów i parsuje wszystkie pliki .json."""
    result: dict[str, dict] = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        json_names = [n for n in zf.namelist() if n.endswith(".json")]
        log.info("Rozpakowuję %d plików JSON z archiwum...", len(json_names))
        for name in json_names:
            file_id = Path(name).stem
            with zf.open(name) as f:
                result[file_id] = json.load(f)
    log.info("Załadowano %d plików JSON", len(result))
    return result
