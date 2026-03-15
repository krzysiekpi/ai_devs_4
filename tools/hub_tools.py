"""
Narzędzia do komunikacji z AI Devs Hub.
Każde narzędzie = schema (opis dla LLM) + handler (implementacja).
"""
import ai_devs

# ---------------------------------------------------------------------------
# get_person_locations
# ---------------------------------------------------------------------------

GET_PERSON_LOCATIONS = {
    "schema": {
        "type": "function",
        "function": {
            "name": "get_person_locations",
            "description": "Zwraca listę współrzędnych GPS miejsc, w których widziano daną osobę.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name":    {"type": "string", "description": "Imię osoby"},
                    "surname": {"type": "string", "description": "Nazwisko osoby"},
                },
                "required": ["name", "surname"],
                "additionalProperties": False,
            },
        },
    },
    "handler": lambda args: _get_person_locations(args["name"], args["surname"]),
}


def _get_person_locations(name: str, surname: str) -> list[dict]:
    result = ai_devs.post_api("/api/location", {
        "apikey": ai_devs.API_KEY, "name": name, "surname": surname,
    })
    return result if isinstance(result, list) else result.get("locations", [])


# ---------------------------------------------------------------------------
# get_access_level
# ---------------------------------------------------------------------------

GET_ACCESS_LEVEL = {
    "schema": {
        "type": "function",
        "function": {
            "name": "get_access_level",
            "description": "Zwraca poziom dostępu danej osoby.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name":       {"type": "string",  "description": "Imię osoby"},
                    "surname":    {"type": "string",  "description": "Nazwisko osoby"},
                    "birth_year": {"type": "integer", "description": "Rok urodzenia (np. 1987)"},
                },
                "required": ["name", "surname", "birth_year"],
                "additionalProperties": False,
            },
        },
    },
    "handler": lambda args: _get_access_level(args["name"], args["surname"], args["birth_year"]),
}


def _get_access_level(name: str, surname: str, birth_year: int) -> int:
    result = ai_devs.post_api("/api/accesslevel", {
        "apikey": ai_devs.API_KEY, "name": name, "surname": surname, "birthYear": birth_year,
    })
    return result.get("accessLevel")
