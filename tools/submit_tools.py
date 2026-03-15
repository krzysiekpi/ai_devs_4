"""
Fabryka narzędzia submit_answer — działa dla każdego zadania kursu.
"""
import ai_devs


def make_submit_tool(task: str, answer_properties: dict, required: list[str], answer_mapper: callable) -> dict:
    """
    Buduje kompletne narzędzie submit_answer (schema + handler) dla danego zadania.

    Args:
        task:               nazwa zadania (np. "findhim")
        answer_properties:  pola odpowiedzi w formacie JSON Schema
        required:           lista wymaganych pól
        answer_mapper:      funkcja (args: dict) -> dict, przekształca argumenty
                            agenta na format wymagany przez /verify

    Zwraca dict {"schema": ..., "handler": ...} gotowy do TOOLS_REGISTRY.

    Przykład:
        SUBMIT = make_submit_tool(
            task="findhim",
            answer_properties={
                "name":         {"type": "string"},
                "surname":      {"type": "string"},
                "access_level": {"type": "integer"},
                "power_plant":  {"type": "string"},
            },
            required=["name", "surname", "access_level", "power_plant"],
            answer_mapper=lambda args: {
                "name": args["name"],
                "surname": args["surname"],
                "accessLevel": args["access_level"],
                "powerPlant": args["power_plant"],
            },
        )
    """
    def handler(args: dict) -> dict:
        try:
            return ai_devs.send_answer(task, answer_mapper(args))
        except Exception as e:
            return {"error": str(e)}

    return {
        "schema": {
            "type": "function",
            "function": {
                "name": "submit_answer",
                "description": f"Wysyła końcową odpowiedź dla zadania '{task}' gdy masz pewność co do wyniku.",
                "parameters": {
                    "type": "object",
                    "properties": answer_properties,
                    "required": required,
                    "additionalProperties": False,
                },
            },
        },
        "handler": handler,
    }
