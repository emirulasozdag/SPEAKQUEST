"""/api/chats (#139): free chats with the NPCs of completed quests, with a fake AI client."""

import pytest
from sqlalchemy import func, select, update

from app.engines.categories import SkillCategory
from app.engines.explanation import OWN_EXPLANATIONS
from app.engines.free_chat import MAX_CHAT_MESSAGES
from app.models.dialogue import DialogueMessage, MessageHelp
from app.models.free_chat import FreeChat
from app.models.learning import LanguageError, SkillObservation
from app.models.player import ExplanationLanguage, PlayerProfile
from app.models.quest_progress import QuestProgress
from app.models.story import NpcRelationship, StoryDecision, StoryState
from app.models.user import User
from app.services import free_chat as chat_service
from app.services.ai.client import AiError
from app.routers.dialogue import message_limiter
from app.core.config import get_settings
from app.services.learning import recent_message_ids
from app.services.players import reset_progress
from app.services.users import delete_account
from tests.ai_fakes import reply_json
from tests.test_dialogue_message import EMAIL, headers, seeded, use_ai  # noqa: F401
from tests.test_player_profile import VALID_PROFILE, login_headers
from tests.test_quest_complete import quest_by_slug
from tests.test_quests import complete_in_db

CHATS = "/api/chats"
OTHER_EMAIL = "someone-else@example.com"
# The AI suggests a story action in every fake reply: a chat must ignore it
CHAT_REPLY = reply_json(npc_reply="Oh, that sounds lovely! What else did you do?")
# The AI claims goals and a story reaction anyway: a chat must ignore both
GREEDY_REPLY = reply_json(
    npc_reply="Nice!",
    suggested_story_action="npc_pleased",
    objectives_met=["greet", "introduce_yourself"],
    detected_errors=[],
)
GOODBYE = reply_json(npc_reply="It was lovely to talk to you. See you soon!", detected_errors=[])


@pytest.fixture
def met_alex(db_session, headers):  # noqa: F811
    """The player finished Meet Your Neighbour, so they know Alex; no quest is active."""
    complete_in_db(db_session, EMAIL, "meet_your_neighbor")


def options(client, headers):  # noqa: F811
    return client.get(f"{CHATS}/options", headers=headers)


def start(client, headers, npc="alex", topic=None):  # noqa: F811
    return client.post(CHATS, json={"npc_slug": npc, "topic": topic}, headers=headers)


def say(client, headers, chat_id, text="Yesterday I go to the market."):  # noqa: F811
    return client.post(f"{CHATS}/{chat_id}/messages", json={"message": text}, headers=headers)


def user_id(db_session) -> int:
    return db_session.scalar(select(User.id).where(User.email == EMAIL))


def count(db_session, model, *where) -> int:
    return db_session.scalar(select(func.count()).select_from(model).where(*where))


# --- who the player can chat with -------------------------------------------------------------


def test_every_chat_endpoint_requires_a_token(client):
    assert client.get(f"{CHATS}/options").status_code == 401
    assert client.get(CHATS).status_code == 401
    assert client.post(CHATS, json={"npc_slug": "alex"}).status_code == 401
    assert client.get(f"{CHATS}/1").status_code == 401
    assert client.post(f"{CHATS}/1/messages", json={"message": "Hi"}).status_code == 401
    assert client.post(f"{CHATS}/1/finish").status_code == 401


def test_without_a_character_there_is_no_one_to_chat_with(client):
    no_character = login_headers(client, OTHER_EMAIL)

    assert options(client, no_character).status_code == 409
    assert start(client, no_character).status_code == 409


def test_a_new_player_knows_no_one_yet(client, headers):  # noqa: F811
    body = options(client, headers).json()

    assert body["partners"] == []
    assert body["max_messages"] == MAX_CHAT_MESSAGES
    assert start(client, headers).status_code == 409


def test_after_a_quest_its_npc_can_be_chatted_with(client, headers, met_alex):  # noqa: F811
    body = options(client, headers).json()

    assert [(p["npc_slug"], p["name"], p["open_chat_id"]) for p in body["partners"]] == [("alex", "Alex", None)]
    assert body["partners"][0]["location_name"]
    assert body["quest_active"] is False
    assert body["suggested_topic"] in {
        "present_simple", "past_simple", "question_formation", "prepositions", "vocabulary_usage"
    }


def test_someone_never_finished_a_quest_with_is_refused(client, headers, met_alex):  # noqa: F811
    response = start(client, headers, npc="olivia")

    assert response.status_code == 409
    assert "finish a quest with them" in response.json()["detail"]
    assert start(client, headers, npc="nobody").status_code == 409


def test_no_chat_while_a_quest_is_active(client, headers, met_alex, db_session):  # noqa: F811
    quest = quest_by_slug(db_session, "the_job_interview")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201

    assert options(client, headers).json()["quest_active"] is True
    response = start(client, headers)
    assert response.status_code == 409
    assert "active quest" in response.json()["detail"]


# --- starting -------------------------------------------------------------------------------


def test_a_chat_opens_with_the_npcs_line_about_the_suggested_topic(client, headers, met_alex):  # noqa: F811
    suggested = options(client, headers).json()["suggested_topic"]

    response = start(client, headers)

    assert response.status_code == 201
    chat = response.json()
    assert (chat["npc_slug"], chat["topic"], chat["status"], chat["player_messages"]) == (
        "alex", suggested, "active", 0
    )
    detail = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()
    assert [m["role"] for m in detail["messages"]] == ["npc"]
    assert detail["messages"][0]["text"].startswith("Hello again!")
    assert detail["messages"][0]["text"].endswith(chat_service.OPENING_QUESTIONS[chat_service.SkillCategory(suggested)])


def test_the_player_can_choose_another_topic(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers, topic="prepositions").json()

    assert chat["topic"] == "prepositions"
    detail = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()
    assert "Where do you usually have lunch?" in detail["messages"][0]["text"]


def test_an_unknown_topic_is_a_validation_error(client, headers, met_alex):  # noqa: F811
    assert start(client, headers, topic="cooking").status_code == 422


def test_only_one_chat_is_open_at_a_time(client, headers, met_alex):  # noqa: F811
    first = start(client, headers).json()

    response = start(client, headers)

    assert response.status_code == 409
    assert "already in a chat" in response.json()["detail"]
    assert options(client, headers).json()["partners"][0]["open_chat_id"] == first["id"]


def test_two_chats_started_at_the_same_moment_leave_one(client, headers, met_alex, db_session, monkeypatch):  # noqa: F811
    """Both requests pass the check; the database's unique index lets only one chat through."""
    start(client, headers)
    monkeypatch.setattr(chat_service, "_open_chat", lambda db, user: None)

    response = start(client, headers)

    assert response.status_code == 409
    assert count(db_session, FreeChat, FreeChat.status == "active") == 1


# --- talking --------------------------------------------------------------------------------


def test_a_message_is_answered_and_corrected_like_in_a_quest(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(CHAT_REPLY)

    response = say(client, headers, chat["id"], "Last year I work in a restaurant.")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["npc_reply"] == "Oh, that sounds lovely! What else did you do?"
    assert [c["corrected"] for c in body["corrections"]] == ["Last year I worked in a restaurant."]
    assert body["chat"]["player_messages"] == 1
    assert body["chat"]["status"] == "active"
    assert count(db_session, LanguageError) == 1
    assert count(db_session, SkillObservation) >= 1
    # The skill window counts chat messages like quest messages
    assert body["player_message"]["id"] in recent_message_ids(db_session, user_id(db_session))


def test_a_chat_correction_in_another_language_is_explained_in_the_players_own(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    error = {"category": "past_simple", "original": "I go", "corrected": "I went", "explanation": "Após 'did' usa-se 'go'."}
    use_ai(reply_json(detected_errors=[error]))

    (correction,) = say(client, headers, chat["id"], "Last year I go to Rome.").json()["corrections"]

    ours = OWN_EXPLANATIONS[ExplanationLanguage.TR][SkillCategory.PAST_SIMPLE]
    assert (correction["corrected"], correction["explanation"]) == ("I went", ours)
    assert db_session.scalars(select(LanguageError)).one().explanation == ours


def test_a_chat_message_without_a_preposition_earns_no_credit_for_them(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(reply_json(detected_errors=[], correctly_used=["prepositions", "past_simple"]))

    turn = say(client, headers, chat["id"], "I arrived two days ago.").json()

    assert turn["correctly_used"] == ["past_simple"]
    assert count(db_session, SkillObservation, SkillObservation.category == "prepositions") == 0


def game_state(client, headers, db_session, me):  # noqa: F811
    """Everything a chat must leave alone: XP, trust, flags, chapter, ending, decisions, quests and
    their goals, badges and the streak."""
    db_session.expire_all()
    badges = client.get("/api/player/badges", headers=headers).json()
    return (
        db_session.scalar(select(PlayerProfile.xp).where(PlayerProfile.user_id == me)),
        db_session.scalars(select(NpcRelationship.trust)).all(),
        list(db_session.scalar(select(StoryState.flags).where(StoryState.user_id == me)) or []),
        db_session.scalar(select(StoryState.chapter).where(StoryState.user_id == me)),
        db_session.scalar(select(StoryState.ending).where(StoryState.user_id == me)),
        count(db_session, StoryDecision),
        db_session.execute(select(QuestProgress.status, QuestProgress.objectives_met).order_by(QuestProgress.id)).all(),
        badges["streak"],
        [(badge["slug"], badge["earned"], badge["progress"]) for badge in badges["badges"]],
    )


def test_a_chat_changes_nothing_in_the_game(client, headers, met_alex, db_session):  # noqa: F811
    me = user_id(db_session)
    before = game_state(client, headers, db_session, me)
    chat = start(client, headers).json()
    # Mistake-free messages: in a quest they would count for the streak and the badges
    use_ai(*[GREEDY_REPLY] * 3)
    for _ in range(3):
        body = say(client, headers, chat["id"], "Hello, I am Deniz.").json()
        assert body["status"] == "ok" and body["corrections"] == []
        assert "badges_earned" not in body and "objectives" not in body and "story_action" not in body
    client.post(f"{CHATS}/{chat['id']}/finish", headers=headers)

    assert game_state(client, headers, db_session, me) == before


def test_a_chat_gives_no_xp_trust_flags_or_decisions(client, headers, met_alex, db_session):  # noqa: F811
    me = user_id(db_session)
    before = (
        db_session.scalar(select(PlayerProfile.xp).where(PlayerProfile.user_id == me)),
        db_session.scalars(select(NpcRelationship.trust)).all(),
        list(db_session.scalar(select(StoryState.flags).where(StoryState.user_id == me)) or []),
        db_session.scalar(select(StoryState.chapter).where(StoryState.user_id == me)),
        count(db_session, StoryDecision),
        count(db_session, QuestProgress, QuestProgress.status == "completed"),
    )
    chat = start(client, headers).json()
    use_ai(*[CHAT_REPLY] * 3)
    for _ in range(3):
        assert say(client, headers, chat["id"]).json()["status"] == "ok"
    client.post(f"{CHATS}/{chat['id']}/finish", headers=headers)

    db_session.expire_all()
    after = (
        db_session.scalar(select(PlayerProfile.xp).where(PlayerProfile.user_id == me)),
        db_session.scalars(select(NpcRelationship.trust)).all(),
        list(db_session.scalar(select(StoryState.flags).where(StoryState.user_id == me)) or []),
        db_session.scalar(select(StoryState.chapter).where(StoryState.user_id == me)),
        count(db_session, StoryDecision),
        count(db_session, QuestProgress, QuestProgress.status == "completed"),
    )
    assert after == before


def test_the_prompt_has_no_goals_and_only_continue_as_story_action(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers, topic="past_simple").json()
    fake = use_ai(CHAT_REPLY)

    say(client, headers, chat["id"])

    system, _ = fake.calls[0]
    assert "there are no goals in this conversation" in system
    assert "suggested_story_action must be exactly one of: continue." in system
    assert "the Past Simple" in system
    assert "Alex" in system
    assert "LAST reply" not in system


def test_the_last_message_gets_a_goodbye_and_ends_the_chat(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()
    fake = use_ai(*[CHAT_REPLY] * (MAX_CHAT_MESSAGES - 1), GOODBYE)

    for sent in range(1, MAX_CHAT_MESSAGES + 1):
        body = say(client, headers, chat["id"], f"Message number {sent}.").json()
        assert body["chat"]["player_messages"] == sent
        assert body["chat"]["status"] == ("finished" if sent == MAX_CHAT_MESSAGES else "active")

    assert ["LAST reply" in system for system, _ in fake.calls] == [False] * (MAX_CHAT_MESSAGES - 1) + [True]
    # The goodbye asks no question: the practice focus, which asks for one, is left out of the last prompt
    assert ["PRACTICE FOCUS" in system for system, _ in fake.calls] == [True] * (MAX_CHAT_MESSAGES - 1) + [False]
    response = say(client, headers, chat["id"])
    assert response.status_code == 409
    assert "has ended" in response.json()["detail"]
    # The stored conversation ends with the goodbye
    last = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()["messages"][-1]
    assert (last["role"], last["text"]) == ("npc", "It was lovely to talk to you. See you soon!")


def test_the_player_can_end_a_chat_early_and_ending_twice_changes_nothing(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()

    first = client.post(f"{CHATS}/{chat['id']}/finish", headers=headers).json()
    second = client.post(f"{CHATS}/{chat['id']}/finish", headers=headers).json()

    assert first["status"] == "finished" and first["finished_at"]
    assert second["finished_at"] == first["finished_at"]
    assert say(client, headers, chat["id"]).status_code == 409
    # A new chat can start now
    assert start(client, headers).status_code == 201


def test_without_the_ai_nothing_is_saved(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(AiError("timeout"), AiError("timeout"), AiError("timeout"))
    messages_before = count(db_session, DialogueMessage)

    body = say(client, headers, chat["id"]).json()

    assert body["status"] == "ai_unavailable"
    assert body["chat"]["player_messages"] == 0
    assert count(db_session, DialogueMessage) == messages_before


def test_an_empty_or_too_long_message_is_refused(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()

    assert say(client, headers, chat["id"], "   ").status_code == 422
    assert say(client, headers, chat["id"], "a" * 501).status_code == 422


def test_starting_a_quest_ends_the_open_chat(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    quest = quest_by_slug(db_session, "the_job_interview")

    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201

    detail = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()
    assert detail["chat"]["status"] == "finished"
    assert say(client, headers, chat["id"]).status_code == 409


def test_a_message_that_meets_a_newer_message_saves_nothing(client, headers, met_alex, db_session, monkeypatch):  # noqa: F811
    """Two messages at once: the one that comes back second finds the chat changed."""
    chat = start(client, headers).json()
    real = chat_service.analyze_message

    def another_message_lands(client_, context, text, **options):
        db_session.execute(update(FreeChat).where(FreeChat.id == chat["id"]).values(player_messages=1))
        db_session.commit()
        return real(client_, context, text, **options)

    monkeypatch.setattr(chat_service, "analyze_message", another_message_lands)
    use_ai(CHAT_REPLY)
    before = count(db_session, DialogueMessage)

    response = say(client, headers, chat["id"])

    assert response.status_code == 409
    assert "changed while your message" in response.json()["detail"]
    assert count(db_session, DialogueMessage) == before


def test_chat_messages_share_the_quest_messages_rate_limit(client, headers, met_alex, db_session):  # noqa: F811
    """One limit for every message that calls the AI: quests, chats and line help (routers.dialogue)."""
    settings = get_settings()
    chat = start(client, headers).json()
    for _ in range(settings.dialogue_rate_limit - 1):
        message_limiter.hit(str(user_id(db_session)), settings.dialogue_rate_window_seconds)
    use_ai(CHAT_REPLY)

    assert say(client, headers, chat["id"]).status_code == 200
    response = say(client, headers, chat["id"])
    assert response.status_code == 429


@pytest.fixture
def while_ai_answers(monkeypatch):
    """Run `action` once, during the AI call of a chat message, then let that call finish."""
    real = chat_service.analyze_message
    pending = []

    def hooked(client_, context, text, **options):
        if pending:
            pending.pop()()
        return real(client_, context, text, **options)

    monkeypatch.setattr(chat_service, "analyze_message", hooked)
    return pending.append


def test_no_transaction_is_open_while_the_ai_answers(client, headers, met_alex, db_session, while_ai_answers):  # noqa: F811
    chat = start(client, headers).json()
    seen = []
    while_ai_answers(lambda: seen.append(db_session.in_transaction()))
    use_ai(CHAT_REPLY)

    assert say(client, headers, chat["id"]).status_code == 200
    assert seen == [False]


@pytest.mark.parametrize("what", ["finish", "reset", "delete_account"])
def test_a_message_answered_after_the_chat_is_gone_saves_nothing(
    client, headers, met_alex, db_session, while_ai_answers, what  # noqa: F811
):
    chat = start(client, headers).json()
    me = user_id(db_session)

    def meanwhile():
        if what == "finish":
            chat_service.finish_chat(db_session, me, chat["id"])
        elif what == "reset":
            reset_progress(db_session, me)
        else:
            assert delete_account(db_session, db_session.get(User, me), "secret-pass")

    while_ai_answers(meanwhile)
    use_ai(CHAT_REPLY)
    before = count(db_session, DialogueMessage)

    response = say(client, headers, chat["id"])

    assert response.status_code == 409
    assert count(db_session, DialogueMessage) == (before if what == "finish" else 0)
    assert count(db_session, LanguageError) == 0


# --- reading back ---------------------------------------------------------------------------


def test_past_chats_are_listed_newest_first_and_can_be_read(client, headers, met_alex):  # noqa: F811
    first = start(client, headers).json()
    use_ai(CHAT_REPLY)
    say(client, headers, first["id"], "Last year I work in a restaurant.")
    client.post(f"{CHATS}/{first['id']}/finish", headers=headers)
    second = start(client, headers).json()

    listed = client.get(CHATS, headers=headers).json()["chats"]
    assert [c["id"] for c in listed] == [second["id"], first["id"]]

    detail = client.get(f"{CHATS}/{first['id']}", headers=headers).json()
    assert [m["role"] for m in detail["messages"]] == ["npc", "player", "npc"]
    assert [c["corrected"] for c in detail["messages"][1]["corrections"]] == ["Last year I worked in a restaurant."]
    summary = detail["summary"]
    assert (summary["messages_sent"], summary["understood"], summary["mistakes"], summary["top_category"]) == (
        1, 1, 1, "past_simple"
    )


def test_a_chat_that_ended_without_a_message_is_not_listed(client, headers, met_alex, db_session):  # noqa: F811
    def listed() -> list[int]:
        return [chat["id"] for chat in client.get(CHATS, headers=headers).json()["chats"]]

    ended_by_player = start(client, headers).json()["id"]
    # Still open: the player can go on with it
    assert listed() == [ended_by_player]
    client.post(f"{CHATS}/{ended_by_player}/finish", headers=headers)
    assert listed() == []
    # The page of the chat that has just ended can still be read
    assert client.get(f"{CHATS}/{ended_by_player}", headers=headers).status_code == 200

    start(client, headers)
    quest = quest_by_slug(db_session, "the_job_interview")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201
    assert listed() == []


def test_a_chat_with_one_message_stays_listed_after_a_quest_ends_it(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()["id"]
    use_ai(CHAT_REPLY)
    assert say(client, headers, chat).status_code == 200
    quest = quest_by_slug(db_session, "the_job_interview")
    assert client.post(f"/api/quests/{quest.id}/start", headers=headers).status_code == 201

    chats = client.get(CHATS, headers=headers).json()["chats"]

    assert [(c["id"], c["status"], c["player_messages"]) for c in chats] == [(chat, "finished", 1)]


def test_another_players_chat_is_not_found(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code == 201

    assert client.get(f"{CHATS}/{chat['id']}", headers=other).status_code == 404
    assert say(client, other, chat["id"]).status_code == 404
    assert client.post(f"{CHATS}/{chat['id']}/finish", headers=other).status_code == 404
    assert client.get(CHATS, headers=other).json()["chats"] == []


def test_another_player_cannot_get_help_with_a_chat_line(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()
    line = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()["messages"][0]
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code == 201

    response = client.post(f"/api/dialogue/messages/{line['id']}/help", json={"kind": "simpler"}, headers=other)

    assert response.status_code == 404


def test_the_npcs_lines_in_a_chat_can_be_said_more_simply(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()
    line = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()["messages"][0]
    use_ai('{"text": "Hi! Good to see you. What do you do on Saturday and Sunday?"}')

    response = client.post(f"/api/dialogue/messages/{line['id']}/help", json={"kind": "simpler"}, headers=headers)

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert client.get(f"{CHATS}/{chat['id']}", headers=headers).json()["messages"][0]["helps"]["simpler"]


def test_chat_mistakes_reach_the_mistake_list_and_the_review_deck(client, headers, met_alex):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(CHAT_REPLY)
    say(client, headers, chat["id"], "Last year I work in a restaurant.")

    errors = client.get("/api/learning/errors", headers=headers).json()["errors"]
    assert [(e["quest_id"], e["quest_title"]) for e in errors] == [(None, "Chat with Alex")]
    cards = client.get("/api/learning/review", headers=headers).json()["cards"]
    assert [(c["quest_title"], c["sentence"]) for c in cards] == [
        ("Chat with Alex", "Last year I work in a restaurant.")
    ]


# --- reset and account deletion ---------------------------------------------------------------


def test_a_reset_deletes_the_chats_and_their_messages(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(CHAT_REPLY, '{"text": "Hi! What do you do on Saturday and Sunday?"}')
    say(client, headers, chat["id"])
    line = client.get(f"{CHATS}/{chat['id']}", headers=headers).json()["messages"][0]
    assert client.post(f"/api/dialogue/messages/{line['id']}/help", json={"kind": "simpler"}, headers=headers).status_code == 200
    assert count(db_session, MessageHelp) == 1

    assert client.post("/api/player/reset", headers=headers).status_code == 200

    assert count(db_session, FreeChat) == 0
    assert count(db_session, DialogueMessage, DialogueMessage.free_chat_id.is_not(None)) == 0
    assert count(db_session, LanguageError) == 0
    assert count(db_session, SkillObservation) == 0
    assert count(db_session, MessageHelp) == 0


def test_deleting_the_account_deletes_the_chats(client, headers, met_alex, db_session):  # noqa: F811
    chat = start(client, headers).json()
    use_ai(CHAT_REPLY)
    say(client, headers, chat["id"])

    response = client.request("DELETE", "/api/auth/me", json={"password": "secret-pass"}, headers=headers)

    assert response.status_code in (200, 204)
    assert count(db_session, FreeChat) == 0
    assert count(db_session, DialogueMessage) == 0


def test_a_message_belongs_to_exactly_one_conversation(db_session, met_alex):
    """The database refuses a message with no conversation, and one with two."""
    from sqlalchemy.exc import IntegrityError

    progress = db_session.scalar(select(QuestProgress.id))
    db_session.add(FreeChat(user_id=user_id(db_session), npc_id=1, topic="past_simple", status="finished"))
    db_session.commit()
    chat = db_session.scalar(select(FreeChat.id))
    for quest_progress_id, free_chat_id in ((None, None), (progress, chat)):
        db_session.add(
            DialogueMessage(quest_progress_id=quest_progress_id, free_chat_id=free_chat_id, role="npc", text="Hi")
        )
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()
