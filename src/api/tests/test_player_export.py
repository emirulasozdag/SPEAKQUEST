"""Download my data (#135): GET /api/player/export."""

from datetime import date

import pytest
from sqlalchemy import func, select

from app.content.seed import seed_content
from app.models import Base
from app.models.badge import PlayerBadge
from app.models.content import Npc, QuestTemplate
from app.models.dialogue import DialogueMessage, MessageHelp
from app.models.exercise import ExerciseAnswer, ExerciseRound
from app.models.free_chat import FreeChat
from app.models.learning import LanguageError, PlacementSkill, ReviewCard, SkillObservation
from app.models.quest_progress import QuestProgress
from app.models.reading import ReadingAnswer
from app.models.story import NpcRelationship, StoryDecision
from app.models.user import User
from app.services.player_export import LIST_SECTIONS, NESTED_MODELS, SINGLE_ROW_SECTIONS
from tests.test_player_profile import VALID_PROFILE, login_headers

EXPORT_URL = "/api/player/export"
A_EMAIL = "deniz@example.com"
B_EMAIL = "ece@example.com"
# Content tables are the same for every player; the account is exported field by field
NOT_PLAYER_ROWS = {"locations", "npcs", "quest_templates", "users"}


@pytest.fixture(autouse=True)
def seeded(db_session):
    seed_content(db_session)


def new_player(client, email: str) -> dict[str, str]:
    headers = login_headers(client, email)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=headers).status_code == 201
    return headers


def user_of(db_session, email: str) -> User:
    return db_session.scalar(select(User).where(User.email == email))


def fill_every_table(db_session, email: str, marker: str) -> None:
    """One row in every player table, with the marker in each text a player wrote or got back."""
    uid = user_of(db_session, email).id
    quest = db_session.scalar(select(QuestTemplate).order_by(QuestTemplate.id))
    npc = db_session.scalar(select(Npc).order_by(Npc.id))
    progress = QuestProgress(user_id=uid, quest_template_id=quest.id, status="active", objectives_met=[])
    db_session.add(progress)
    db_session.flush()
    player_line = DialogueMessage(
        quest_progress_id=progress.id, role="player", text=f"{marker} I go there yesterday.",
        communication_success=True, feedback=f"{marker} feedback", correctly_used=["vocabulary"],
    )
    npc_line = DialogueMessage(quest_progress_id=progress.id, role="npc", text=f"{marker} Oh, really?")
    chat = FreeChat(user_id=uid, npc_id=npc.id, topic="past_simple", status="finished", player_messages=1)
    db_session.add_all([player_line, npc_line, chat])
    db_session.flush()
    chat_player_line = DialogueMessage(free_chat_id=chat.id, role="player", text=f"{marker} I like London.")
    chat_npc_line = DialogueMessage(free_chat_id=chat.id, role="npc", text=f"{marker} Me too!")
    exercises = ExerciseRound(
        user_id=uid, category="past_simple", level="A2", status="active", exercise_ids=["past_a2_01"]
    )
    db_session.add_all([chat_player_line, chat_npc_line, exercises])
    db_session.flush()
    db_session.add_all([
        MessageHelp(message_id=npc_line.id, kind="simpler", text=f"{marker} Is that true?"),
        MessageHelp(message_id=chat_npc_line.id, kind="simpler", text=f"{marker} I like it too!"),
        LanguageError(
            user_id=uid, message_id=player_line.id, category="past_simple", original="I go",
            corrected="I went", explanation=f"{marker} explanation", explanation_language="tr",
        ),
        SkillObservation(user_id=uid, message_id=player_line.id, category="past_simple", result="incorrect"),
        PlacementSkill(user_id=uid, category="past_simple", correct=2, total=3),
        ReviewCard(
            user_id=uid, card_key=f"{marker}-card", streak=1, due_on=date(2026, 12, 24),
            last_reviewed_on=date(2026, 12, 21), reviews=2, correct_reviews=1,
        ),
        ExerciseAnswer(
            user_id=uid, round_id=exercises.id, exercise_id="past_a2_01", answer=f"{marker} went", correct=True
        ),
        ReadingAnswer(
            user_id=uid, text_id="a1_lost_cat", question_id="q1.abcdef12", answer=f"{marker} cat", correct=True
        ),
        PlayerBadge(user_id=uid, badge_slug="first_words"),
        StoryDecision(user_id=uid, quest_template_id=quest.id, decision_key=f"{marker}-decision", choice="help"),
        NpcRelationship(user_id=uid, npc_id=npc.id, trust=2),
    ])
    db_session.commit()


def export(client, headers):
    return client.get(EXPORT_URL, headers=headers)


def row_count(db_session) -> int:
    tables = [table for table in Base.metadata.sorted_tables if table.name not in NOT_PLAYER_ROWS]
    return sum(db_session.scalar(select(func.count()).select_from(table)) for table in tables)


# --- what is in the file ---------------------------------------------------------------------


def test_the_file_has_every_part_of_the_players_data(client, db_session):
    headers = new_player(client, A_EMAIL)
    fill_every_table(db_session, A_EMAIL, "alpha")

    response = export(client, headers)

    assert response.status_code == 200
    data = response.json()
    assert data["format"] == "speakquest-player-data" and data["version"] == 1
    assert data["account"]["email"] == A_EMAIL
    assert data["character"]["character_name"] == VALID_PROFILE["character_name"]
    assert data["character"]["xp"] == 0
    assert data["story"]["chapter"] == 1
    for section in LIST_SECTIONS.values():
        assert len(data[section]) == 1, section

    quest = data["quests"][0]
    assert quest["quest_title"]
    assert [message["text"] for message in quest["messages"]] == ["alpha I go there yesterday.", "alpha Oh, really?"]
    assert quest["messages"][0]["feedback"] == "alpha feedback"
    assert quest["messages"][1]["help"][0]["text"] == "alpha Is that true?"
    assert data["mistakes"][0] | {"corrected": "I went", "explanation": "alpha explanation"} == data["mistakes"][0]
    assert data["level_test"][0] | {"category": "past_simple", "correct": 2, "total": 3} == data["level_test"][0]
    assert data["review_cards"][0]["due_on"] == "2026-12-24"
    # Exercise rounds and the answers in them (#176)
    assert data["exercise_rounds"][0]["exercise_ids"] == ["past_a2_01"]
    exercise_answer = data["exercise_answers"][0]
    assert (exercise_answer["answer"], exercise_answer["correct"]) == ("alpha went", True)
    assert exercise_answer["round_id"] == data["exercise_rounds"][0]["id"]
    # The reading corner (#188): which question, without the mark it is stored with
    reading_answer = data["reading_answers"][0]
    assert (reading_answer["answer"], reading_answer["question_id"]) == ("alpha cat", "q1")
    assert reading_answer["text_title"] == "Lost cat!"
    assert data["decisions"][0]["quest_title"] == quest["quest_title"]
    assert data["trust"][0]["npc_name"] and data["trust"][0]["trust"] == 2
    assert data["badges"][0]["badge_slug"] == "first_words"
    # Free chats (#139) carry their own messages; quest messages stay in the quest
    chat = data["chats"][0]
    assert chat["npc_name"] == data["trust"][0]["npc_name"] and chat["topic"] == "past_simple"
    assert [message["text"] for message in chat["messages"]] == ["alpha I like London.", "alpha Me too!"]
    assert chat["messages"][1]["help"][0]["text"] == "alpha I like it too!"
    for message in quest["messages"] + chat["messages"]:
        assert "quest_progress_id" not in message and "free_chat_id" not in message


def test_the_password_hash_the_token_version_and_other_players_are_never_in_the_file(client, db_session):
    headers = new_player(client, A_EMAIL)
    new_player(client, B_EMAIL)
    fill_every_table(db_session, A_EMAIL, "alpha")
    fill_every_table(db_session, B_EMAIL, "bravo")
    user = user_of(db_session, A_EMAIL)

    response = export(client, headers)
    text = response.text

    # The chats carry no marker of their own: their ids show that only A's are in the file
    mine = db_session.scalars(select(FreeChat.id).where(FreeChat.user_id == user.id).order_by(FreeChat.id)).all()
    assert [chat["id"] for chat in response.json()["chats"]] == mine

    assert "password" not in text and "token_version" not in text
    assert user.password_hash not in text
    assert "user_id" not in text
    assert "bravo" not in text and B_EMAIL not in text
    assert "alpha" in text


def test_dates_are_utc_with_their_time_zone(client, db_session):
    headers = new_player(client, A_EMAIL)

    data = export(client, headers).json()

    assert data["account"]["created_at"].endswith("+00:00")
    assert data["character"]["created_at"].endswith("+00:00")


def test_a_player_without_a_character_gets_the_account_only(client):
    headers = login_headers(client, A_EMAIL)

    data = export(client, headers).json()

    assert data["account"]["email"] == A_EMAIL
    assert data["character"] is None and data["story"] is None
    assert all(data[section] == [] for section in LIST_SECTIONS.values())


# --- how it is sent --------------------------------------------------------------------------


def test_it_downloads_as_a_dated_json_file_that_is_never_cached(client):
    headers = new_player(client, A_EMAIL)

    response = client.get(EXPORT_URL, headers={**headers, "X-Time-Zone": "Europe/Istanbul"})

    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"].startswith('attachment; filename="speakquest-my-data-20')
    assert response.headers["content-disposition"].endswith('.json"')
    assert response.headers["cache-control"] == "no-store"
    # Indented and with real letters (Turkish explanations), so a person can read the file
    assert response.text.startswith('{\n  "format"')


def test_downloading_changes_nothing(client, db_session):
    headers = new_player(client, A_EMAIL)
    fill_every_table(db_session, A_EMAIL, "alpha")
    before = row_count(db_session)

    assert export(client, headers).status_code == 200

    db_session.expire_all()
    assert row_count(db_session) == before


def test_too_many_downloads_are_refused_for_a_while_but_only_for_that_player(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "export_rate_limit", 2)
    a = new_player(client, A_EMAIL)
    b = new_player(client, B_EMAIL)

    assert [export(client, a).status_code for _ in range(2)] == [200, 200]
    refused = export(client, a)

    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0
    assert "wait" in refused.json()["detail"]
    assert export(client, b).status_code == 200


def test_the_download_needs_a_token(client):
    assert client.get(EXPORT_URL).status_code == 401


# --- every table is exported ------------------------------------------------------------------


def test_every_table_with_player_data_is_in_the_export():
    """A new table with player data must get a section in services/player_export.py."""
    exported = {model.__tablename__ for model in (*SINGLE_ROW_SECTIONS, *LIST_SECTIONS, *NESTED_MODELS)}
    every_table = {table.name for table in Base.metadata.sorted_tables}

    assert every_table - NOT_PLAYER_ROWS == exported


def test_rows_below_a_quest_are_exported_inside_it():
    """Only messages hang below quest_progress, and only the help below a message lacks a user_id."""
    def referencing(name: str) -> set[str]:
        return {t.name for t in Base.metadata.sorted_tables if any(fk.column.table.name == name for fk in t.foreign_keys)}

    assert referencing("quest_progress") == {"dialogue_messages"}
    assert referencing("free_chats") == {"dialogue_messages"}
    below_messages = {name for name in referencing("dialogue_messages") if "user_id" not in Base.metadata.tables[name].c}
    assert below_messages == {"message_helps"}
