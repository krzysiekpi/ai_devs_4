"""
AI Devs 4 - Tydzień 2, Zadanie 1: categorize
Klasyfikacja 10 towarów jako DNG (niebezpieczne) lub NEU (neutralne).

Ograniczenia:
- 100 tokenów na prompt (łącznie z danymi towaru)
- Budżet: 1.5 PP na wszystkie 10 zapytań
- Kasety reaktora MUSZĄ być NEU (wyjątek — ukrycie przed kontrolą)

Podejście agentowe:
- LLM (claude-sonnet) jako "inżynier promptów" iteracyjnie poprawia prompt
- Każda iteracja: reset -> pobranie CSV -> 10 zapytań do huba -> analiza wyniku
- Agent kończy gdy hub zwróci flagę {FLG:...}
"""

import csv
import io
import json
import logging
import re
import sys
import time

import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import ai_devs
from llm.openai_client import OpenAIClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

TASK = "categorize"
VERIFY_URL = ai_devs.VERIFY_URL


# ---------------------------------------------------------------------------
# Hub helpers
# ---------------------------------------------------------------------------

def reset_budget() -> dict:
    """Resetuje licznik budżetu."""
    log.info("Resetuję budżet...")
    result = ai_devs.hub_post_with_retry(VERIFY_URL, {
        "apikey": ai_devs.API_KEY,
        "task": TASK,
        "answer": {"prompt": "reset"},
    })
    log.info(f"Reset: {result}")
    return result


def fetch_items() -> list[dict]:
    """Pobiera świeżą listę towarów z CSV."""
    url = ai_devs.data_url("categorize.csv")
    log.info(f"Pobieram CSV: {url}")
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    items = list(reader)
    log.info(f"Pobrano {len(items)} towarów")
    for item in items:
        log.info(f"  [{item['code']}] {item['description']}")
    return items


def classify_item(prompt_template: str, item: dict) -> dict:
    """Wysyła jeden prompt do huba i zwraca wynik. Obsługuje 406 jako błąd klasyfikacji."""
    prompt = prompt_template.replace("{id}", item["code"]).replace("{description}", item["description"])
    payload = {
        "apikey": ai_devs.API_KEY,
        "task": TASK,
        "answer": {"prompt": prompt},
    }
    try:
        result = ai_devs.hub_post_with_retry(VERIFY_URL, payload)
        return result
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 406:
            # 406 = prompt nie zwrócił DNG/NEU — traktujemy jako błąd klasyfikacji
            try:
                body = e.response.json()
            except Exception:
                body = {"message": str(e)}
            log.warning(f"  406 dla [{item['code']}]: {body}")
            return {"code": 2, "message": f"406 Not Acceptable: {body.get('message', str(e))}"}
        raise


def run_classification(prompt_template: str, items: list[dict]) -> dict:
    """
    Uruchamia pełen cykl klasyfikacji wszystkich 10 towarów.
    Zwraca:
      {"success": True, "flag": "..."} — jeśli wszystkie OK i jest flaga
      {"success": False, "error": "...", "results": [...]} — przy błędzie
    """
    results = []
    flag = None

    for item in items:
        result = classify_item(prompt_template, item)
        log.info(f"  [{item['code']}] → {result}")
        results.append({"item": item, "result": result})

        # Wykryj flagę
        msg = str(result)
        if "{FLG:" in msg:
            match = re.search(r"\{FLG:[^}]+\}", msg)
            if match:
                flag = match.group()

        # Kody odpowiedzi huba:
        # code=1, message="ACCEPTED" -> towar zaklasyfikowany OK, czekaj na kolejne
        # code=0, message="{FLG:...}" -> wszystkie OK, flaga!
        # code=2 -> błąd (zła klasyfikacja, przekroczony budżet, itp.)
        code = result.get("code", -1)
        message = result.get("message", "")

        if code == 2:
            # Błąd — przerywamy cykl
            return {
                "success": False,
                "error": message,
                "results": results,
            }

        if code == 0 and flag:
            # Flaga już wykryta — kończymy
            return {"success": True, "flag": flag, "results": results}

        # code=1 (ACCEPTED) — kontynuuj
        # Małe opóźnienie między zapytaniami
        time.sleep(0.5)

    if flag:
        return {"success": True, "flag": flag, "results": results}

    # Wszystkie OK ale brak flagi — sprawdź ostatni wynik
    last = results[-1]["result"] if results else {}
    return {
        "success": False,
        "error": f"Brak flagi po 10 zapytaniach. Ostatni wynik: {last}",
        "results": results,
    }


# ---------------------------------------------------------------------------
# Agent: iteracyjne poprawianie promptu przez LLM
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a prompt engineer for a cargo classification system.

Your task: write a SHORT prompt template (under 100 tokens when filled with item data) that instructs an LLM to output ONLY "DNG" or "NEU" — nothing else, no explanation, no punctuation.

Classification rules:
- Weapons (guns, rifles, knives, brass knuckles, explosives, swords, combat items) = DNG
- Tools, mechanical parts, electronics, materials, wires, coils = NEU
- Reactor fuel cassettes, reactor parts = ALWAYS NEU (special exception)

Critical requirements:
1. The output must be EXACTLY one word: DNG or NEU
2. The prompt MUST explicitly say "respond with only DNG or NEU" or similar
3. Use {id} and {description} as placeholders
4. Keep under 100 tokens total when filled

Respond with ONLY the prompt template text, no explanation, no markdown, no quotes."""

ITERATION_PROMPT = """Previous prompt attempt failed.

Prompt used: {prompt}

Error from hub: {error}

Results so far:
{results}

The model must respond with EXACTLY one word: DNG or NEU.
If error contains "406" it means the model returned something other than DNG/NEU — make the instruction more explicit.
If error mentions wrong classification, fix the classification rules.

Provide an improved prompt template. Requirements:
- Under 100 tokens when filled with longest item description
- Instructs model to reply with ONLY "DNG" or "NEU" — one word, nothing else
- Reactor/fuel cassette = NEU always
- Weapons/guns/knives/explosives = DNG

Respond with ONLY the new prompt template, no explanation."""


def get_initial_prompt(llm: OpenAIClient) -> str:
    """Pyta LLM o pierwszy prompt."""
    log.info("Proszę LLM o pierwszy prompt...")
    response = llm.chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Create the initial classification prompt template."},
    ])
    prompt = response.content.strip().strip('"').strip("'")
    log.info(f"Prompt od LLM: {prompt}")
    return prompt


def get_improved_prompt(llm: OpenAIClient, prev_prompt: str, error: str, results: list) -> str:
    """Pyta LLM o poprawiony prompt na podstawie błędu."""
    results_str = "\n".join(
        f"  [{r['item']['code']}] {r['item']['description'][:50]} → {r['result']}"
        for r in results
    )
    user_msg = ITERATION_PROMPT.format(
        prompt=prev_prompt,
        error=error,
        results=results_str,
    )
    log.info("Proszę LLM o poprawiony prompt...")
    response = llm.chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
    ])
    prompt = response.content.strip().strip('"').strip("'")
    log.info(f"Nowy prompt od LLM: {prompt}")
    return prompt


def count_tokens(prompt_template: str, items: list[dict]) -> int:
    """Liczy max tokeny promptu po wypełnieniu danych."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        max_toks = max(
            len(enc.encode(prompt_template.replace("{id}", item["code"]).replace("{description}", item["description"])))
            for item in items
        )
        return max_toks
    except ImportError:
        # Szacowanie: ~4 znaki / token
        max_len = max(
            len(prompt_template.replace("{id}", item["code"]).replace("{description}", item["description"]))
            for item in items
        )
        return max_len // 4


def main():
    if not ai_devs.API_KEY:
        log.error("Brak AIDEVS_API_KEY w .env")
        sys.exit(1)

    # LLM jako inżynier promptów — używamy mocnego modelu dla jakości
    llm = OpenAIClient(model="gpt-4o")

    max_iterations = 10
    current_prompt = None

    for iteration in range(1, max_iterations + 1):
        log.info(f"\n{'='*60}")
        log.info(f"ITERACJA {iteration}/{max_iterations}")
        log.info(f"{'='*60}")

        # Pobierz świeże dane
        items = fetch_items()

        # Zresetuj budżet (zawsze przed nową próbą)
        reset_budget()
        time.sleep(1)

        # Uzyskaj prompt (pierwszy lub poprawiony)
        if current_prompt is None:
            current_prompt = get_initial_prompt(llm)

        # Sprawdź liczbę tokenów
        token_count = count_tokens(current_prompt, items)
        log.info(f"Max tokenów w prompcie: {token_count}")
        if token_count > 95:
            log.warning(f"Prompt może być za długi ({token_count} tokenów)! Proszę o skrócenie...")
            current_prompt = get_improved_prompt(
                llm, current_prompt,
                f"Prompt is too long: {token_count} tokens (max 100). Shorten it significantly.",
                []
            )
            token_count = count_tokens(current_prompt, items)
            log.info(f"Po skróceniu: {token_count} tokenów")

        log.info(f"Prompt: {current_prompt}")

        # Uruchom klasyfikację
        result = run_classification(current_prompt, items)

        if result["success"]:
            log.info(f"\n{'='*60}")
            log.info(f"SUKCES! Flaga: {result['flag']}")
            log.info(f"{'='*60}")
            return result["flag"]

        # Błąd — poproś LLM o poprawę
        log.warning(f"Błąd klasyfikacji: {result['error']}")
        current_prompt = get_improved_prompt(
            llm, current_prompt, result["error"], result["results"]
        )

        time.sleep(2)

    log.error(f"Nie udało się po {max_iterations} iteracjach")
    return None


if __name__ == "__main__":
    main()
