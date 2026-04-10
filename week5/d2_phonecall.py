"""
AI Devs 4 - Tydzień 5, Zadanie 2: phonecall
Rozmowa audio z operatorem systemu transportu ludzi. Celem jest ustalenie
której z trzech dróg (RD224, RD472, RD820) jest bezpieczna do przerzutu,
a następnie wyłączenie monitoringu na tej drodze.

Kluczowe: rozmowa musi przebiegać w ścisłej kolejności kroków. Każdy
krok to jedna wiadomość audio. Zapytaj agenta, co powiedzieć,
wyślij audio, czekaj na odpowiedź operatora.
"""
import base64
import io
import json
import logging
import os
import sys
from pathlib import Path

import requests

import ai_devs
from llm.openai_client import OpenAIClient
from tools.submit_tools import make_submit_tool

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

TASK = "phonecall"


# ============================================================================
# Audio helpers
# ============================================================================


def text_to_speech(text: str, voice: str = "echo") -> bytes:
    """Konwertuje polski tekst na MP3 przy użyciu OpenAI TTS API."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.audio.speech.create(
        model="tts-1",
        voice=voice,
        input=text,
        response_format="mp3",
    )
    return response.content


def speech_to_text(audio_bytes: bytes) -> str:
    """Transkrybuje MP3 audio przy użyciu OpenAI Whisper API."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.audio.transcriptions.create(
        model="whisper-1",
        file=("audio.mp3", io.BytesIO(audio_bytes), "audio/mpeg"),
        language="pl",
    )
    return response.text


# ============================================================================
# Conversation management
# ============================================================================


def send_audio_message(message: str) -> str | None:
    """
    Wysyła jedną wiadomość audio do operatora.
    Zwraca transkrypcję odpowiedzi operatora lub None jeśli błąd.
    """
    log.info("📝 Wysyłam: %s", message)

    # 1. TTS: tekst → MP3
    try:
        mp3_bytes = text_to_speech(message)
        log.info("  ✓ MP3 wygenerowany (%d bajtów)", len(mp3_bytes))
    except Exception as e:
        log.error("  ✗ Błąd TTS: %s", e)
        return None

    # 2. Base64
    audio_base64 = base64.b64encode(mp3_bytes).decode("utf-8")

    # 3. Wysłanie do hub
    try:
        response = ai_devs.send_answer(TASK, {"audio": audio_base64})
    except requests.exceptions.HTTPError as e:
        log.error("  ✗ HTTP Error: %s", e)
        if hasattr(e, 'response'):
            log.error("     Response: %s", e.response.text[:500])
        return None
    except Exception as e:
        log.error("  ✗ Błąd: %s", e)
        return None

    # 4. Parsowanie odpowiedzi
    code = response.get("code")
    message_text = response.get("message", "")
    audio_response = response.get("audio")

    log.debug("  Response: code=%s has_audio=%s has_message=%s",
              code, bool(audio_response), bool(message_text))

    # Check for conversation error
    if code == -771:
        log.error("  ✗ Rozmowa spalona (code -771). Musimy zacząć od nowa.")
        return None

    # Transkrybuj odpowiedź audio operatora
    if audio_response:
        try:
            audio_bytes = base64.b64decode(audio_response)
            log.info("  ✓ Audio operatora (%d bajtów)", len(audio_bytes))
            transcribed = speech_to_text(audio_bytes)
            log.info("🎙️ Operator: %s", transcribed)
            return transcribed
        except Exception as e:
            log.error("  ✗ Błąd transkrypcji: %s", e)
            return None

    # Odpowiedź tekstowa
    if message_text:
        log.info("📨 Operator: %s", message_text)
        return message_text

    return "(brak odpowiedzi)"


# ============================================================================
# Agent for conversation planning
# ============================================================================


def ask_agent_what_to_say(context: str) -> str:
    """Zapytaj agenta (LLM), co powiedzieć w następnym kroku."""
    client = OpenAIClient()

    prompt = f"""{context}

Odpowiedz TYLKO jedno zdanie w języku polskim, które ma zostać powiedziane operatorowi.
Zdanie powinno być naturalne, krótkie i bezpośrednie.
Nie dodawaj żadnych wyjaśnień ani formatowania."""

    response = client.chat(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content or ""
    # Czyść odpowiedź - może mieć cudzysłowy lub inne artefakty
    text = text.strip().strip('"\'')
    return text


# ============================================================================
# Main flow
# ============================================================================


def main() -> bool:
    log.info("=" * 60)
    log.info("Zadanie 5.2: %s", TASK)
    log.info("=" * 60)

    # Faza 1: Inicjacja sesji
    log.info("📞 Inicjalizacja sesji...")
    try:
        start_response = ai_devs.send_answer(TASK, {"action": "start"})
        code = start_response.get("code")
        log.info("✓ Start: code=%s", code)
    except Exception as e:
        log.error("✗ Błąd inicjacji: %s", e)
        return False

    # Faza 2: Sekwencja rozmowy
    conversation_history = []

    # Krok 1: Reprezentacja (this message worked with code 120)
    log.info("\n[Krok 1] Reprezentacja")
    msg1 = "Cześć, Tymon Gajewski."
    resp1 = send_audio_message(msg1)
    if resp1 is None:
        log.error("Rozmowa spalona w kroku 1")
        return False
    conversation_history.append({"my": msg1, "operator": resp1})

    # Krok 2: Pytanie o drogi - try shorter message
    log.info("\n[Krok 2] Pytanie o drogi")
    msg2 = "Pytam o drogę RD224."
    resp2 = send_audio_message(msg2)
    if resp2 is None:
        log.error("Rozmowa spalona w kroku 2")
        return False
    conversation_history.append({"my": msg2, "operator": resp2})

    # Krok 3: Inne drogi
    log.info("\n[Krok 3] Pytanie o drugą drogę")
    msg3 = "A RD472?"
    resp3 = send_audio_message(msg3)
    if resp3 is None:
        log.error("Rozmowa spalona w kroku 3")
        return False
    conversation_history.append({"my": msg3, "operator": resp3})

    # Krok 4: Trzecia droga
    log.info("\n[Krok 4] Pytanie o trzecią drogę")
    msg4 = "I RD820?"
    resp4 = send_audio_message(msg4)
    if resp4 is None:
        log.error("Rozmowa spalona w kroku 4")
        return False
    conversation_history.append({"my": msg4, "operator": resp4})

    # Analiza: które drogi są przejezdne?
    log.info("\n[Analiza] Którą drogę wybrać?")
    all_responses = " ".join([r.get("operator", "") for r in conversation_history])
    context = f"""Operator powiedział: {all_responses}

Na podstawie odpowiedzi operatora, które drogi (RD224, RD472, RD820) są przejezdne?
Odpowiedź w formacie: przejezdne drogi to: RD..., RD...

Jeśli operator nie wyjaśnił jasno, wypisz: RD224"""

    client = OpenAIClient()
    analysis = client.chat(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": context}],
    )
    passable_roads_text = analysis.content or ""
    log.info("Analiza: %s", passable_roads_text)

    # Ekstrakcja numerów dróg z odpowiedzi
    passable_roads = []
    for road_code in ["RD224", "RD472", "RD820"]:
        if road_code in passable_roads_text:
            passable_roads.append(road_code)

    if not passable_roads:
        passable_roads = ["RD224"]  # fallback

    # Krok 5: Prośba o wyłączenie monitoringu
    log.info("\n[Krok 5] Prośba o wyłączenie monitoringu")
    roads_str = ", ".join(passable_roads)
    msg5 = f"Wyłącz monitoring na drodze {roads_str}."
    resp5 = send_audio_message(msg5)
    if resp5 is None:
        log.error("Rozmowa spalona w kroku 5")
        return False
    conversation_history.append({"my": msg5, "operator": resp5})

    # Krok 6: Hasło
    log.info("\n[Krok 6] Podanie hasła")
    msg6 = "Hasło: BARBAKAN."
    resp6 = send_audio_message(msg6)
    if resp6 is None:
        log.error("Rozmowa spalona w kroku 6")
        return False
    conversation_history.append({"my": msg6, "operator": resp6})

    # Faza 3: Przesłanie odpowiedzi
    log.info("\n[Faza 3] Przesłanie odpowiedzi")
    log.info("Przejezdne drogi: %s", passable_roads)

    try:
        result = ai_devs.send_answer(TASK, {"passable_roads": passable_roads})
        log.info("✓ Odpowiedź wysłana: %s", result)
    except Exception as e:
        log.error("✗ Błąd wysyłania odpowiedzi: %s", e)
        return False

    # Ekstrakcja flagi
    flag = ai_devs.extract_flag(result)
    if flag:
        log.info("✨ Flaga: %s", flag)
        return True

    log.warning("❌ Brak flagi w odpowiedzi")
    log.debug("Pełna odpowiedź: %s", result)
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except KeyboardInterrupt:
        log.info("Przerwane przez użytkownika")
        sys.exit(1)
    except Exception as exc:
        log.exception("Błąd: %s", exc)
        sys.exit(1)
