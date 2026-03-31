"""
Tydzień 1, Dzień 1 – zadanie people
Znajdź mężczyzn z Grudziądza w wieku 20-40 pracujących w transporcie.
"""
import json
import logging
import sys
from datetime import datetime

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
from llm.openai_client import OpenAIClient
from llm.base import LLMClient

log = logging.getLogger(__name__)

CURRENT_YEAR = datetime.now().year  # nie hardcodujemy — obliczamy dynamicznie
MIN_AGE = 20
MAX_AGE = 40

TAGS = ["IT", "transport", "edukacja", "medycyna", "praca z ludźmi", "praca z pojazdami", "praca fizyczna"]

TAG_DESCRIPTIONS = {
    "IT": "programiści, administratorzy systemów, inżynierowie oprogramowania, analitycy IT",
    "transport": "kierowcy, logistycy, spedytorzy, kurierzy, operatorzy transportu, dyspozytorzy transportu",
    "edukacja": "nauczyciele, wykładowcy, trenerzy, instruktorzy, pedagodzy",
    "medycyna": "lekarze, pielęgniarki, ratownicy medyczni, farmaceuci, pracownicy ochrony zdrowia",
    "praca z ludźmi": "handlowcy, obsługa klienta, menedżerowie, pracownicy socjalni, sprzedawcy",
    "praca z pojazdami": "mechanicy, kierowcy, operatorzy maszyn, serwisanci pojazdów",
    "praca fizyczna": "pracownicy budowlani, magazynierzy, robotnicy, pracownicy fizyczni",
}


def filter_people(people: list[dict]) -> list[dict]:
    filtered = []
    for p in people:
        gender = p.get("gender", "").strip().upper()
        city = p.get("birthPlace", "").strip()
        birth_date = p.get("birthDate", "").strip()
        try:
            born_year = int(birth_date[:4])
        except (ValueError, IndexError):
            continue
        age = CURRENT_YEAR - born_year
        if gender == "M" and city == "Grudziądz" and MIN_AGE <= age <= MAX_AGE:
            filtered.append(p)
    return filtered


def tag_jobs_batch(people: list[dict], client: OpenAIClient | None = None) -> list[list[str]]:
    """Przypisuje tagi zawodowe przez LLM w jednym wywołaniu (structured output)."""
    llm = client or OpenAIClient()

    tag_desc_text = "\n".join(f"- {tag}: {desc}" for tag, desc in TAG_DESCRIPTIONS.items())
    numbered_jobs = "\n".join(f"{i + 1}. {p.get('job', '').strip()}" for i, p in enumerate(people))

    response = llm.chat(
        messages=[{"role": "user", "content": (
            f"Przypisz tagi do poniższych stanowisk pracy. Dostępne tagi i ich opisy:\n{tag_desc_text}\n\n"
            f"Jedna osoba może mieć wiele tagów. Lista stanowisk:\n{numbered_jobs}\n\n"
            "Zwróć wyniki dla wszystkich rekordów w formacie JSON."
        )}],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "assign_tags",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "results": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "index": {"type": "integer"},
                                    "tags": {"type": "array", "items": {"type": "string", "enum": TAGS}},
                                },
                                "required": ["index", "tags"],
                                "additionalProperties": False,
                            },
                        }
                    },
                    "required": ["results"],
                    "additionalProperties": False,
                },
            },
        },
    )

    results = json.loads(response.content)["results"]
    tags_per_person = [[] for _ in people]
    for item in results:
        tags_per_person[item["index"] - 1] = item["tags"]
    return tags_per_person


def get_suspects(client: LLMClient | None = None) -> list[dict]:
    """Zwraca listę podejrzanych (mężczyźni z Grudziądza w branży transport)."""
    people = ai_devs.fetch_csv(ai_devs.data_url("people.csv"))
    filtered = filter_people(people)
    tags_list = tag_jobs_batch(filtered, client)
    return [
        {
            "name": p.get("name", "").strip(),
            "surname": p.get("surname", "").strip(),
            "born": int(p.get("birthDate", "")[:4]),
        }
        for p, tags in zip(filtered, tags_list)
        if "transport" in tags
    ]


def main():
    log.info("Pobieranie danych...")
    people = ai_devs.fetch_csv(ai_devs.data_url("people.csv"))
    filtered = filter_people(people)
    log.info(f"Filtracja (M, Grudziądz, wiek {MIN_AGE}-{MAX_AGE}): {len(filtered)} osób")

    if not filtered:
        log.warning("Brak osób spełniających kryteria.")
        return False

    log.info("Tagowanie zawodów przez LLM...")
    tags_list = tag_jobs_batch(filtered)

    answer = [
        {
            "name": p.get("name", "").strip(),
            "surname": p.get("surname", "").strip(),
            "gender": p.get("gender", "").strip().upper(),
            "born": int(p.get("birthDate", "")[:4]),
            "city": p.get("birthPlace", "").strip(),
            "tags": tags,
        }
        for p, tags in zip(filtered, tags_list)
        if "transport" in tags
    ]

    log.info(f"Osoby z tagiem 'transport': {len(answer)}")
    log.info(json.dumps(answer, ensure_ascii=False, indent=2))

    if not answer:
        log.warning("Brak osób z tagiem transport — nie wysyłam odpowiedzi.")
        return False

    result = ai_devs.send_answer("people", answer)
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("Flaga: %s", flag)
        return True
    log.warning("Brak flagi: %s", result)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
