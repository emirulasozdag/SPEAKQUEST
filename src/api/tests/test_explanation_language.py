"""The language mistakes are explained in (#133): Turkish or English, chosen on the profile."""

import dataclasses
import re

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.main import app
from app.models.learning import LanguageError
from app.models.player import ExplanationLanguage, PlayerProfile
from app.schemas.player import ProfileUpdateRequest
from app.services.ai.client import get_ai_client
from app.services.ai.prompts import build_prompt
from tests.ai_fakes import FakeAiClient, job_interview_context, reply_json
from tests.test_dialogue_message import (  # noqa: F401  (fixtures)
    EMAIL,
    README_EXAMPLE,
    headers,
    interview,
    seeded,
    send,
    use_ai,
)
from tests.test_player_profile import PROFILE_URL, VALID_PROFILE, login_headers

EN = "Use the past form of the verb for something that has finished."
TR = "Geçmişte bitmiş olaylarda fiilin geçmiş hali kullanılır."


def mistake(explanation: str) -> dict:
    return {
        "category": "past_simple",
        "original": "Last year I work in a restaurant.",
        "corrected": "Last year I worked in a restaurant.",
        "explanation": explanation,
    }


def set_language(client, headers, language: str | None):
    body = dict(VALID_PROFILE)
    if language is not None:
        body["explanation_language"] = language
    return client.put(PROFILE_URL, json=body, headers=headers)


# --- profile -----------------------------------------------------------------------------------


def test_a_new_character_explains_in_turkish(client):
    headers = login_headers(client, "new@example.com")

    response = client.put(PROFILE_URL, json=VALID_PROFILE, headers=headers)

    assert response.json()["explanation_language"] == "tr"


def test_the_choice_is_saved_and_returned(client):
    headers = login_headers(client, "new@example.com")

    assert set_language(client, headers, "en").json()["explanation_language"] == "en"
    assert client.get(PROFILE_URL, headers=headers).json()["explanation_language"] == "en"
    assert set_language(client, headers, "tr").json()["explanation_language"] == "tr"


def test_a_request_without_the_field_keeps_the_saved_language(client):
    headers = login_headers(client, "new@example.com")
    set_language(client, headers, "en")

    response = set_language(client, headers, None)

    assert response.json()["explanation_language"] == "en"


def test_an_explicit_null_means_the_same_as_leaving_the_field_out(client):
    """A deliberate choice: only a missing or null field keeps the saved language, any other
    value that is not tr or en is refused."""
    headers = login_headers(client, "new@example.com")
    set_language(client, headers, "en")

    response = client.put(PROFILE_URL, json={**VALID_PROFILE, "explanation_language": None}, headers=headers)

    assert response.status_code == 200
    assert response.json()["explanation_language"] == "en"


@pytest.mark.parametrize("value", ["de", "TR", "", "turkish", 1, True, ["en"]])
def test_an_unknown_language_is_rejected_and_nothing_changes(client, value):
    headers = login_headers(client, "new@example.com")
    set_language(client, headers, "en")

    response = client.put(PROFILE_URL, json={**VALID_PROFILE, "explanation_language": value}, headers=headers)

    assert response.status_code == 422
    assert client.get(PROFILE_URL, headers=headers).json()["explanation_language"] == "en"


def test_the_database_refuses_an_unknown_language(db_session):
    from sqlalchemy.exc import IntegrityError

    from app.models.user import User

    db_session.add(User(email="x@example.com", password_hash="x"))
    db_session.flush()
    db_session.add(
        PlayerProfile(
            user_id=1, character_name="X", avatar=1, english_level="A2", learning_goal="work", explanation_language="de"
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_the_request_schema_leaves_the_field_optional():
    request = ProfileUpdateRequest.model_validate(VALID_PROFILE)

    assert request.explanation_language is None
    with pytest.raises(ValidationError):
        ProfileUpdateRequest.model_validate({**VALID_PROFILE, "explanation_language": "fr"})


# --- prompt ------------------------------------------------------------------------------------

OLD_LINE = '"explanation" is ONE short sentence in Turkish.'


def test_the_default_prompt_is_the_one_the_evaluation_measured():
    context = job_interview_context()

    assert context.explanation_language is ExplanationLanguage.TR
    assert OLD_LINE in build_prompt(context, "Hi").system


def test_english_changes_only_the_language_of_the_explanation():
    turkish = build_prompt(job_interview_context(), "Hi")
    english = build_prompt(
        dataclasses.replace(job_interview_context(), explanation_language=ExplanationLanguage.EN), "Hi"
    )

    assert '"explanation" is ONE short sentence in simple English.' in english.system
    assert english.system == turkish.system.replace(OLD_LINE, '"explanation" is ONE short sentence in simple English.')
    assert english.user == turkish.user
    assert "Turkish" not in english.system


def test_the_npc_and_the_feedback_stay_english_in_both_languages():
    for language in ExplanationLanguage:
        system = build_prompt(dataclasses.replace(job_interview_context(), explanation_language=language), "Hi").system
        assert "feedback is one short, kind sentence to the player in simple English" in system
        assert re.search(r"\byou speak British English\b", system, re.IGNORECASE)


# --- dialogue flow -----------------------------------------------------------------------------


def stored(db_session) -> list[LanguageError]:
    return list(db_session.scalars(select(LanguageError).order_by(LanguageError.id)))


def test_the_prompt_asks_for_the_chosen_language_and_the_mistake_remembers_it(
    client, headers, interview, db_session  # noqa: F811
):
    set_language(client, headers, "en")
    fake = use_ai(reply_json(detected_errors=[mistake(EN)]))

    body = send(client, headers, README_EXAMPLE).json()

    assert "ONE short sentence in simple English" in fake.calls[0][0]
    assert body["corrections"][0]["explanation_language"] == "en"
    assert [e.explanation_language for e in stored(db_session)] == ["en"]


def test_a_player_who_never_chose_gets_turkish(client, headers, interview, db_session):  # noqa: F811
    fake = use_ai(reply_json(detected_errors=[mistake(TR)]))

    body = send(client, headers, README_EXAMPLE).json()

    assert OLD_LINE in fake.calls[0][0]
    assert body["corrections"][0]["explanation_language"] == "tr"
    assert [e.explanation_language for e in stored(db_session)] == ["tr"]


def test_old_explanations_keep_their_language_after_the_choice_changes(
    client, headers, interview, db_session  # noqa: F811
):
    use_ai(reply_json(detected_errors=[mistake(TR)]))
    send(client, headers, README_EXAMPLE)
    set_language(client, headers, "en")
    use_ai(reply_json(detected_errors=[mistake(EN)]))
    send(client, headers, README_EXAMPLE)

    errors = client.get("/api/learning/errors", headers=headers).json()["errors"]
    history = client.get(f"/api/dialogue/history/{interview.id}", headers=headers).json()["messages"]

    # Newest first: the English one, then the Turkish one written before the change
    assert [(e["explanation"], e["explanation_language"]) for e in errors] == [(EN, "en"), (TR, "tr")]
    shown = [c for m in history for c in m["corrections"]]
    assert [(c["explanation"], c["explanation_language"]) for c in shown] == [(TR, "tr"), (EN, "en")]


def test_a_change_while_the_ai_answers_does_not_mislabel_the_explanation(
    client, headers, interview, db_session  # noqa: F811
):
    """The prompt asked for English; the player switches to Turkish before the reply comes back."""

    class SwitchingAi(FakeAiClient):
        def complete(self, system, user, deadline=None):
            profile = db_session.scalar(select(PlayerProfile))
            profile.explanation_language = "tr"
            db_session.commit()
            return super().complete(system, user, deadline)

    set_language(client, headers, "en")
    app.dependency_overrides[get_ai_client] = lambda: SwitchingAi(reply_json(detected_errors=[mistake(EN)]))

    body = send(client, headers, README_EXAMPLE).json()

    assert body["corrections"][0]["explanation_language"] == "en"
    assert [e.explanation_language for e in stored(db_session)] == ["en"]
    assert client.get(PROFILE_URL, headers=headers).json()["explanation_language"] == "tr"


def test_an_unclear_message_stores_no_explanation_in_any_language(
    client, headers, interview, db_session  # noqa: F811
):
    set_language(client, headers, "en")
    use_ai(reply_json(communication_success=False, detected_errors=[mistake(EN)]))

    assert send(client, headers, "Banana window.").json()["corrections"] == []
    assert stored(db_session) == []
