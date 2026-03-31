"""
AI Devs 4 - Tydzień 2, Zadanie 4: mailbox (final)
Wyszukiwanie w skrzynce mailowej:
- date: kiedy planuje się atak (YYYY-MM-DD)
- password: hasło do systemu
- confirmation_code: kod SEC-[32 znaki]
"""

import logging
import re
import sys

import ai_devs

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

TASK = "mailbox"
ZMAIL_API = "https://hub.ag3nts.org/api/zmail"
API_KEY = ai_devs.API_KEY


def zmail_api_call(action: str, **kwargs) -> dict:
    """Wysyła zapytanie do API zmail."""
    payload = {"apikey": API_KEY, "action": action, **kwargs}
    return ai_devs.hub_post_with_retry(ZMAIL_API, payload)


def get_inbox(page: int = 1, perPage: int = 20) -> list[dict]:
    """Pobiera listę wiadomości z inbox."""
    try:
        result = zmail_api_call("getInbox", page=page, perPage=perPage)
        return result.get("items", [])
    except Exception as e:
        log.error(f"Błąd przy getInbox: {e}")
        return []


def get_message(message_id: str) -> str:
    """Pobiera pełną zawartość wiadomości."""
    try:
        result = zmail_api_call("getMessages", ids=[message_id])

        messages = result.get("items", result.get("data", []))
        if not messages:
            return ""

        msg = messages[0]
        # Łączymy pola nagłówkowe i treść (bez linii "Date:" — to data wysłania, nie atak)
        content = f"""
From: {msg.get('from', 'N/A')}
To: {msg.get('to', 'N/A')}
Subject: {msg.get('subject', 'N/A')}

{msg.get('message', '')}
{msg.get('body', '')}
{msg.get('text', '')}
"""
        return content
    except Exception as e:
        log.error(f"Błąd przy getMessages({message_id}): {e}")
        return ""


def extract_all(text: str, from_addr: str = "") -> dict:
    """Ekstrakcja wszystkich informacji z wiadomości.

    Parametr from_addr używany do priorytetyzacji daty ataku:
    data wyciągana tylko z maili od Wiktora (proton.me/pm.me) lub
    zawierających słowa kluczowe ataku — unikamy fałszywych trafień
    w zwykłej korespondencji biurowej.
    """
    info = {
        "date": None,
        "password": None,
        "confirmation_code": None
    }

    # Data: tylko z maili od Wiktora lub z kontekstem ataku
    from_lower = from_addr.lower()
    is_wiktor = "proton.me" in from_lower or "pm.me" in from_lower
    text_lower = text.lower()
    has_attack_context = any(kw in text_lower for kw in
                             ("atak", "attack", "pwr6132pl", "podejrzana", "suspici"))

    if is_wiktor or has_attack_context:
        date_patterns = [
            r'\b(20\d{2}-\d{2}-\d{2})\b',
            r'\b(\d{4}/\d{2}/\d{2})\b',
        ]
        for pattern in date_patterns:
            match = re.search(pattern, text)
            if match:
                info["date"] = match.group(1).replace('/', '-')
                log.info(f"  → date: {info['date']}")
                break

    # Confirmation code: SEC-[32 znaki alfanumeryczne]
    code_match = re.search(r'SEC-[A-Za-z0-9]{32}', text)
    if code_match:
        info["confirmation_code"] = code_match.group(0)
        log.info(f"  → confirmation_code: {code_match.group(0)}")

    # Password: szukamy po kontekście
    pwd_patterns = [
        r'hasłem:\s*\n\s*(\S+)',                  # "hasłem:\nWARTOSC" (Polish, next line)
        r'(?:password|pass|passwd)[:\s=]+(\S+)',   # English: "password: VALUE"
        r'logować się\s+\S+\s*:\s*\n?\s*(\S+)',   # "logować się hasłem:\nVALUE"
    ]
    for pattern in pwd_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            pwd = match.group(1).strip('.,;"\'-')
            if len(pwd) >= 6:
                info["password"] = pwd
                log.info(f"  → password: {pwd}")
                break

    return info


def main():
    log.info("=" * 70)
    log.info("Zadanie 4: mailbox - wyszukiwanie danych od Wiktora")
    log.info("=" * 70)

    found = {
        "date": None,
        "password": None,
        "confirmation_code": None
    }

    processed = set()

    # Przeglądamy całą skrzynkę - iterujemy do końca (brak wyników = stop)
    for page in range(1, 20):  # max 20 stron jako zabezpieczenie
        if all(found.values()):
            log.info("✓ Znaleźliśmy wszystkie dane!")
            break

        log.info(f"\n--- Strona {page} ---")

        items = get_inbox(page=page, perPage=20)

        if not items:
            log.info("Koniec skrzynki")
            break

        for item in items:
            msg_id = item.get("messageID")
            row_id = item.get("rowID")
            from_addr = item.get("from", "")
            subject = item.get("subject", "")

            if msg_id in processed:
                continue

            processed.add(msg_id)

            log.info(f"📧 [{row_id}] From: {from_addr}, Subject: {subject[:60]}")

            # Pobieramy pełną wiadomość
            content = get_message(msg_id)

            if not content:
                continue

            log.debug(f"Content:\n{content[:300]}...\n")

            # Ekstrakcja
            extracted = extract_all(content, from_addr=from_addr)

            # Updateujemy found
            for key, value in extracted.items():
                if value and not found[key]:
                    found[key] = value

    # Wysyłanie
    log.info("\n" + "=" * 70)
    log.info(f"Wyniki: {found}")

    answer = {k: v for k, v in found.items() if v}

    if not answer:
        log.error("✗ Nie znaleźliśmy żadnych danych!")
        return False

    log.info(f"Wysyłam: {answer}")

    try:
        response = ai_devs.send_answer(TASK, answer)
        log.info(f"Odpowiedź: {response}")

        flag = ai_devs.extract_flag(response)
        if flag:
            log.info(f"🎉 SUKCES! Flaga: {flag}")
            return True

        log.warning(f"Brak flagi. Odpowiedź: {response}")

    except Exception as e:
        log.error(f"Błąd przy wysyłaniu: {e}")

    return False


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        log.info("\nPrzerwano")
        sys.exit(1)
    except Exception as e:
        log.exception(f"Błąd: {e}")
        sys.exit(1)
