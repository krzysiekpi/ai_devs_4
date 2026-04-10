"""
AI Devs 4 - Tydzień 4, Zadanie 5: foodwarehouse
Zarządzanie zamówieniami magazynu żywności dla miast Centrali.

Strategia (deterministyczna):
  1. Pobierz food4cities.json → lista miast i zapotrzebowanie
  2. Zapytaj bazę SQLite (tabela destinations) o kody destination każdego miasta
  3. Pobierz pierwszego aktywnego użytkownika (tabela users) jako creatora
  4. Wygeneruj podpis SHA1 przez signatureGenerator(login, birthday)
  5. Dla każdego miasta: utwórz zamówienie (creatorID, destination, signature)
     i dopisz towary w trybie batch
  6. Wywołaj done → odbierz flagę
"""
import logging
import sys

import requests

import ai_devs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "foodwarehouse"
VERIFY_URL = "https://hub.ag3nts.org/verify"
API_KEY = ai_devs.API_KEY
FOOD_DATA_URL = "https://hub.ag3nts.org/dane/food4cities.json"


def call(answer: dict) -> dict:
    r = requests.post(
        VERIFY_URL,
        json={"apikey": API_KEY, "task": TASK, "answer": answer},
        timeout=30,
    )
    return r.json()


def db_query(query: str) -> list:
    """Wysyła zapytanie SELECT do bazy i zwraca listę wierszy."""
    r = call({"tool": "database", "query": query})
    if r.get("code", -1) < 0:
        log.error("Błąd zapytania '%s': %s", query, r)
        return []
    # Dane są w kluczu 'rows', nie 'message'
    return r.get("rows", [])


def generate_signature(login: str, birthday: str, destination: int) -> str:
    """Generuje podpis SHA1 per-destination na podstawie danych użytkownika."""
    r = call({
        "tool": "signatureGenerator",
        "action": "generate",
        "login": login,
        "birthday": birthday,
        "destination": destination,
    })
    log.info("SignatureGen(%s, dest=%d): code=%s", login, destination, r.get("code"))
    return r.get("hash", "")


def create_order(title: str, creator_id: int, destination: int, signature: str) -> str:
    """Tworzy zamówienie i zwraca jego ID."""
    r = call({
        "tool": "orders",
        "action": "create",
        "title": title,
        "creatorID": creator_id,
        "destination": destination,
        "signature": signature,
    })
    log.info("Create '%s' (dest=%s): code=%s msg=%s", title, destination, r.get("code"), r.get("message"))
    # ID jest w r['order']['id']
    order = r.get("order", {})
    return str(order.get("id", ""))


def append_items(order_id: str, items: dict) -> dict:
    """Dopisuje towary do zamówienia (batch mode)."""
    r = call({
        "tool": "orders",
        "action": "append",
        "id": order_id,
        "items": items,
    })
    log.info("Append(%s): code=%s", order_id, r.get("code"))
    return r


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 4.5: %s", TASK)
    log.info("=" * 60)

    # 1. Dane o zapotrzebowaniu miast
    food_data = ai_devs.fetch_json(FOOD_DATA_URL)
    city_names = list(food_data.keys())
    log.info("Miasta: %s", city_names)

    # 2. Pobierz kody destination dla każdego miasta z bazy
    dest_map: dict[str, int] = {}
    for city in city_names:
        rows = db_query(f"SELECT destination_id FROM destinations WHERE name = '{city}'")
        if rows:
            dest_map[city.lower()] = int(rows[0]["destination_id"])
        else:
            # Próbuj case-insensitive
            rows = db_query(
                f"SELECT destination_id, name FROM destinations WHERE LOWER(name) = LOWER('{city}')"
            )
            if rows:
                dest_map[city.lower()] = int(rows[0]["destination_id"])
            else:
                log.warning("Brak destination dla '%s'", city)

    log.info("Mapa destination: %s", dest_map)

    # 3. Pobierz creatora z bazy — musi mieć rolę "Obsługa transportów" (role_id=2)
    users = db_query(
        "SELECT user_id, login, birthday FROM users WHERE is_active = 1 AND role = 2 LIMIT 1"
    )
    if not users:
        log.error("Brak aktywnych użytkowników w bazie!")
        return False

    creator = users[0]
    creator_id = int(creator["user_id"])
    login = creator["login"]
    birthday = creator["birthday"]
    log.info("Creator: id=%d login=%s birthday=%s", creator_id, login, birthday)

    # 4. Reset stanu zamówień
    reset_r = call({"tool": "reset"})
    log.info("Reset: code=%s", reset_r.get("code"))

    # 5. Utwórz zamówienia — podpis generowany osobno dla każdego destination
    created = 0
    for city_name, city_items in food_data.items():
        city_key = city_name.lower()
        destination = dest_map.get(city_key)

        if destination is None:
            log.error("Brak destination dla '%s'!", city_name)
            continue

        # Generuj podpis specyficzny dla tego destination
        signature = generate_signature(login, birthday, destination)
        if not signature or len(signature) < 10:
            log.error("Nie udało się wygenerować podpisu dla '%s'!", city_name)
            continue

        title = f"Dostawa dla {city_name}"
        order_id = create_order(title, creator_id, destination, signature)

        if not order_id or order_id in ("", "None"):
            log.error("Nie udało się utworzyć zamówienia dla '%s'!", city_name)
            continue

        append_r = append_items(order_id, city_items)
        if append_r.get("code", -1) < 0:
            log.warning("Problem z dopisaniem towarów do '%s': %s", city_name, append_r)

        created += 1
        log.info("OK: %s (ID=%s, %d towarów)", city_name, order_id, len(city_items))

    log.info("Utworzono %d/%d zamówień.", created, len(food_data))

    # 7. Done
    done_r = call({"tool": "done"})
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
