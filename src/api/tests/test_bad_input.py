"""Input the database cannot hold: a NUL character in a text, a number larger than an integer column.

PostgreSQL refuses both, which used to reach the player as a 500. The endpoints come from the app's
own OpenAPI description, so a new endpoint is tried here without anyone adding it. SQLite stores a NUL
and larger numbers without a word: run these tests with TEST_DATABASE_URL too, as the CI does.
"""

import json
import random
import re

from sqlalchemy import func, select

from app.core.config import get_settings
from app.main import app
from app.models.dialogue import DialogueMessage
from app.models.player import PlayerProfile
from app.schemas.request import MAX_DB_INTEGER
from tests.ai_fakes import reply_json
from tests.test_dialogue_message import EMAIL, headers, seeded, use_ai  # noqa: F401
from tests.test_player_profile import VALID_PROFILE
from tests.test_quest_complete import quest_by_slug
from tests.test_quests import complete_in_db

API = app.openapi()
NUL = "Hi\x00there"
HUGE = 99999999999999999999
BAD_IDS = [HUGE, MAX_DB_INTEGER + 1, 2**63, 0, -1, -HUGE]

# Bodies that are fine, so that the id is the only thing wrong with the request
BODIES = {
    "/api/dialogue/messages/{message_id}/help": {"kind": "simpler"},
    "/api/exercises/rounds/{round_id}/answers": {"exercise_id": "a", "answer": "is"},
    "/api/chats/{chat_id}/messages": {"message": "Hello there."},
    "/api/learning/review/{error_id}/answer": {"answer": "is"},
}


def operations():
    for path, methods in API["paths"].items():
        for method, operation in methods.items():
            yield method.upper(), path, operation


def parameters(place: str, kind: str) -> list[tuple[str, str, str]]:
    return [
        (method, path, parameter["name"])
        for method, path, operation in operations()
        for parameter in operation.get("parameters", [])
        if parameter["in"] == place and parameter["schema"].get("type") == kind
    ]


def body_fields() -> list[tuple[str, str, str]]:
    found = []
    for method, path, operation in operations():
        if "requestBody" in operation:
            name = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[1]
            found += [(method, path, field) for field in API["components"]["schemas"][name]["properties"]]
    return found


def test_the_lists_below_are_not_empty():
    """The lists are read from the app: an empty one would let every test here pass."""
    assert ("GET", "/api/dialogue/history/{quest_id}", "quest_id") in parameters("path", "integer")
    assert ("GET", "/api/learning/errors", "offset") in parameters("query", "integer")
    assert ("GET", "/api/reading/texts/{text_id}", "text_id") in parameters("path", "string")
    assert {field for _, _, field in body_fields()} >= {"character_name", "message", "answer", "text", "writing"}


# --- numbers --------------------------------------------------------------------------------------


def test_an_id_no_row_can_have_is_not_found(client, headers):  # noqa: F811
    for method, path, name in parameters("path", "integer"):
        for value in BAD_IDS:
            address = path.replace(f"{{{name}}}", str(value))

            response = client.request(method, address, headers=headers, json=BODIES.get(path))

            assert response.status_code == 404, f"{method} {address}: {response.text}"
            # The endpoint's own sentence, not a list of validation errors
            assert isinstance(response.json()["detail"], str), f"{method} {address}: {response.text}"


def test_a_number_out_of_range_in_the_address_is_refused(client, headers):  # noqa: F811
    for method, path, name in parameters("query", "integer"):
        for value in (HUGE, MAX_DB_INTEGER + 1, -HUGE):
            response = client.request(method, path, params={name: value}, headers=headers)

            assert response.status_code == 422, f"{method} {path} {name}={value}: {response.text}"
            assert response.json()["detail"][0]["loc"] == ["query", name]


def test_the_largest_offset_is_an_empty_page(client, headers):  # noqa: F811
    response = client.get("/api/learning/errors", params={"offset": MAX_DB_INTEGER}, headers=headers)

    assert response.status_code == 200
    assert response.json()["errors"] == []


def test_a_decision_in_a_quest_that_cannot_exist_is_not_found(client, headers):  # noqa: F811
    for value in BAD_IDS:
        body = {"quest_id": value, "decision_id": "help_alex_move", "option_id": "help"}

        assert client.post("/api/story/decision", json=body, headers=headers).status_code == 404, value


# --- text -----------------------------------------------------------------------------------------


def test_a_nul_in_any_field_of_a_body_is_refused(client, headers, monkeypatch):  # noqa: F811
    # The demo login is not there at all outside demo mode
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    for method, path, field in body_fields():
        address = re.sub(r"\{\w+\}", "1", path)

        response = client.request(method, address, json={field: NUL}, headers=headers)

        assert response.status_code == 422, f"{method} {path} {field}: {response.text}"
        errors = {error["loc"][-1]: error for error in response.json()["detail"]}
        assert errors[field]["type"] == "nul_character", f"{method} {path} {field}"
        assert errors[field]["msg"] == "Your text has a character that cannot be used. Type it again."
        assert "there" not in response.text


def test_a_nul_deeper_in_a_body_is_refused(client, headers):  # noqa: F811
    for answers in ({"q\x00": 1}, {"q": [["\x00"]]}):
        response = client.post("/api/placement/result", json={"answers": answers}, headers=headers)

        assert response.status_code == 422
        assert response.json()["detail"][0]["type"] == "nul_character"


def test_a_deeply_nested_body_is_refused(client):  # noqa: F811
    body = '{"email": ' + "[" * 2000 + "]" * 2000 + ', "password": "x"}'

    response = client.post("/api/auth/login", content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422


def test_a_nul_in_the_address_is_not_found(client, headers):  # noqa: F811
    bodies = {"answers": {"question_id": "q1", "answer": "True"}, "retelling": {"text": "It is about a cat."}}
    for method, path, name in parameters("path", "string"):
        address = path.replace(f"{{{name}}}", "a%00b")

        response = client.request(method, address, headers=headers, json=bodies.get(path.rsplit("/", 1)[1]))

        assert response.status_code == 404, f"{method} {path}: {response.text}"


def test_half_a_character_is_refused(client, headers):  # noqa: F811
    """One half of an emoji is valid JSON, but no database can store it either."""
    body = json.dumps({**VALID_PROFILE, "character_name": "Deniz\ud83d"})

    response = client.put("/api/player/profile", content=body, headers={**headers, "Content-Type": "application/json"})

    assert response.status_code == 422


def test_a_character_name_with_a_nul_changes_nothing(client, headers, db_session):  # noqa: F811
    response = client.put("/api/player/profile", json={**VALID_PROFILE, "character_name": "De\x00niz"}, headers=headers)

    assert response.status_code == 422
    assert [error["loc"] for error in response.json()["detail"]] == [["body", "character_name"]]
    assert db_session.scalar(select(PlayerProfile.character_name)) == VALID_PROFILE["character_name"]


def test_a_quest_message_with_a_nul_never_reaches_the_ai(client, headers, db_session):  # noqa: F811
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201
    fake = use_ai(reply_json())

    response = client.post("/api/dialogue/message", json={"message": NUL}, headers=headers)
    half = client.post(
        "/api/dialogue/message",
        content=json.dumps({"message": "Hi \ud800"}),
        headers={**headers, "Content-Type": "application/json"},
    )

    assert response.status_code == half.status_code == 422
    assert fake.calls == []
    assert db_session.scalar(select(func.count()).select_from(DialogueMessage)) == 1


def test_a_chat_message_with_a_nul_never_reaches_the_ai(client, headers, db_session):  # noqa: F811
    complete_in_db(db_session, EMAIL, "meet_your_neighbor")
    chat = client.post("/api/chats", json={"npc_slug": "alex"}, headers=headers).json()
    fake = use_ai(reply_json())

    response = client.post(f"/api/chats/{chat['id']}/messages", json={"message": NUL}, headers=headers)

    assert response.status_code == 422
    assert fake.calls == []
    assert len(client.get(f"/api/chats/{chat['id']}", headers=headers).json()["messages"]) == 1


def test_other_unusual_characters_are_still_welcome(client, headers):  # noqa: F811
    name = "Şükrü 👩‍🚀"

    response = client.put("/api/player/profile", json={**VALID_PROFILE, "character_name": name}, headers=headers)

    assert response.status_code == 200
    assert response.json()["character_name"] == name


def test_random_text_never_breaks_the_server(client, headers):  # noqa: F811
    rng = random.Random(20261222)
    pieces = ["\x00", "\x01", "\x7f", "\x85", "\u2028", "\u200b", "\ufeff", "\uffff", "\ud800", "\U0001f600", "ş", "'", "\\", "%", " ", "a"]
    json_headers = {**headers, "Content-Type": "application/json"}
    for _ in range(80):
        text = "".join(rng.choices(pieces, k=rng.randint(0, 12)))
        requests = [
            ("PUT", "/api/player/profile", {**VALID_PROFILE, "character_name": text}),
            ("POST", "/api/story/decision", {"quest_id": 1, "decision_id": text, "option_id": text}),
            ("POST", "/api/learning/review/1/answer", {"answer": text}),
            ("POST", "/api/chats", {"npc_slug": text}),
        ]
        for method, path, body in requests:
            response = client.request(method, path, content=json.dumps(body), headers=json_headers)
            assert response.status_code < 500, (path, ascii(text))
