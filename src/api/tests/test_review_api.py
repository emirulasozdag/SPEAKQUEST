"""The review deck, My words and rule cards through the API (#121): real mistakes from the dialogue
flow, answers checked and scheduled on the server, only ever the logged-in player's own."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, func, select, update

from app.content.schema import load_rules
from app.content.seed import seed_content
from app.core.days import today_in
from app.engines.categories import SkillCategory
from app.engines.review import CARDS_PER_DAY, REVIEW_INTERVALS_DAYS
from app.models.learning import LanguageError, ReviewCard
from app.models.user import User
from app.routers.dialogue import message_limiter
from app.services import review as review_service
from tests.ai_fakes import reply_json
from tests.test_dialogue_message import headers, interview, send, use_ai  # noqa: F401
from tests.test_player_profile import VALID_PROFILE, login_headers

LEARNING = "/api/learning"
REVIEW = f"{LEARNING}/review"
OTHER_EMAIL = "someone-else@example.com"


@pytest.fixture(autouse=True)
def seeded(db_session):
    seed_content(db_session)


def mistake(original: str = "I arrive", corrected: str = "I arrived", category: str = "past_simple") -> dict:
    return {"category": category, "original": original, "corrected": corrected, "explanation": "Kısa açıklama."}


def say(client, headers, text: str, *mistakes: dict, practice: bool = False) -> None:  # noqa: F811
    use_ai(reply_json(detected_errors=list(mistakes), correctly_used=[]))
    body = {"message": text}
    if practice:
        body["practice"] = True
    assert client.post("/api/dialogue/message", json=body, headers=headers).json()["status"] == "ok"


def deck(client, headers) -> dict:  # noqa: F811
    response = client.get(REVIEW, headers=headers)
    assert response.status_code == 200
    return response.json()


def answer(client, headers, error_id: int, text: str):  # noqa: F811
    return client.post(f"{REVIEW}/{error_id}/answer", json={"answer": text}, headers=headers)


@pytest.mark.parametrize("path", ["/review", "/words", "/rules"])
def test_every_new_endpoint_requires_a_token(client, path):
    assert client.get(f"{LEARNING}{path}").status_code == 401


def test_answering_requires_a_token(client):
    assert client.post(f"{REVIEW}/1/answer", json={"answer": "x"}).status_code == 401


# --- the deck ---------------------------------------------------------------------------------


def test_a_new_player_has_an_empty_deck(client, headers):  # noqa: F811
    body = deck(client, headers)

    assert body == {
        "cards": [],
        "answered_today": 0,
        "cards_per_day": CARDS_PER_DAY,
        "later": 0,
        "over_limit": 0,
        "learned": 0,
        "next_due_on": None,
    }


def test_mistakes_from_the_conversation_become_cards_without_their_correction(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    say(client, headers, "I work in a bank in Monday.", mistake("in Monday", "on Monday", "prepositions"))

    cards = deck(client, headers)["cards"]

    assert [(card["category"], card["original"], card["is_new"]) for card in cards] == [
        ("past_simple", "I arrive", True),
        ("prepositions", "in Monday", True),
    ]
    assert cards[0]["sentence"] == "Yesterday I arrive in London."
    assert cards[0]["quest_title"] == interview.title
    assert "corrected" not in cards[0]


def test_the_same_mistake_again_is_still_one_card(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    say(client, headers, "Then I arrive at the office.", mistake("I arrive", "I arrived."))

    cards = deck(client, headers)["cards"]

    assert len(cards) == 1
    assert cards[0]["sentence"] == "Then I arrive at the office."


def test_practice_messages_give_no_cards(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrived in Londn.", mistake("Londn", "London", "vocabulary_usage"), practice=True)

    assert deck(client, headers)["cards"] == []


def test_the_deck_never_shows_another_players_mistakes(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code == 201

    assert deck(client, other)["cards"] == []


# --- answering --------------------------------------------------------------------------------


def test_a_right_answer_is_checked_and_the_card_comes_back_later(client, headers, interview, db_session):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]

    response = answer(client, headers, card["error_id"], "  i ARRIVED. ")

    assert response.status_code == 200
    body = response.json()
    assert body["correct"] is True
    assert (body["corrected"], body["corrected_sentence"]) == ("I arrived", "Yesterday I arrived in London.")
    assert (body["streak"], body["learned"], body["left_today"]) == (1, False, 0)
    assert date.fromisoformat(body["due_on"]) == today_in() + timedelta(days=REVIEW_INTERVALS_DAYS[0])
    after = deck(client, headers)
    assert (after["cards"], after["answered_today"], after["later"]) == ([], 1, 1)
    row = db_session.scalar(select(ReviewCard))
    assert (row.reviews, row.correct_reviews) == (1, 1)


def test_the_whole_corrected_sentence_is_a_right_answer_too(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]

    assert answer(client, headers, card["error_id"], "Yesterday I arrived in London").json()["correct"] is True


def test_a_message_with_two_mistakes_shows_and_accepts_the_fully_corrected_sentence(client, headers, interview):  # noqa: F811
    say(
        client,
        headers,
        "Every morning I drinks tea and I goes to work.",
        mistake("I drinks", "I drink", "present_simple"),
        mistake("I goes", "I go", "present_simple"),
    )
    cards = deck(client, headers)["cards"]
    assert len(cards) == 2
    right = "Every morning I drink tea and I go to work."

    for card in cards:
        body = answer(client, headers, card["error_id"], right).json()
        assert (body["correct"], body["corrected_sentence"]) == (True, right)


def test_a_wrong_answer_shows_the_correction_and_brings_the_card_back_tomorrow(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]

    body = answer(client, headers, card["error_id"], "I arrive").json()

    assert body["correct"] is False
    assert body["corrected"] == "I arrived"
    assert body["explanation"] == "Kısa açıklama."
    assert body["explanation_language"] == "tr"
    assert body["streak"] == 0
    assert date.fromisoformat(body["due_on"]) == today_in() + timedelta(days=1)


def test_the_answer_keeps_the_language_the_explanation_was_written_in(client, headers, interview, db_session):  # noqa: F811
    """An English explanation stays labelled English on the card (#133 met #121)."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    db_session.execute(update(LanguageError).values(explanation="Use the past.", explanation_language="en"))
    db_session.commit()
    card = deck(client, headers)["cards"][0]

    body = answer(client, headers, card["error_id"], "I arrive").json()

    assert (body["explanation"], body["explanation_language"]) == ("Use the past.", "en")


def test_a_card_is_answered_once_a_day(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    assert answer(client, headers, card["error_id"], "I arrive").status_code == 200

    response = answer(client, headers, card["error_id"], "I arrived")

    assert response.status_code == 409
    assert "today's review" in response.json()["detail"]


def test_an_older_mistake_behind_the_same_card_answers_it(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    first = deck(client, headers)["cards"][0]["error_id"]
    say(client, headers, "Then I arrive at the office.", mistake())

    # The whole sentence the page showed is right, though the card now shows the newer sentence
    body = answer(client, headers, first, "Yesterday I arrived in London.").json()
    assert body["correct"] is True
    assert body["corrected_sentence"] == "Yesterday I arrived in London."
    assert deck(client, headers)["cards"] == []


def test_another_players_mistake_cannot_be_answered(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    other = login_headers(client, OTHER_EMAIL)

    assert answer(client, other, card["error_id"], "I arrived").status_code == 404
    assert answer(client, headers, 999_999, "I arrived").status_code == 404


@pytest.mark.parametrize("text", ["", "   ", "\t\n", "x" * 501])
def test_an_empty_or_too_long_answer_is_refused(client, headers, interview, text):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]

    assert answer(client, headers, card["error_id"], text).status_code == 422
    # The card is still there to answer today
    assert deck(client, headers)["cards"][0]["error_id"] == card["error_id"]


def test_the_card_says_where_the_mistake_is_as_javascript_counts(client, headers, interview):  # noqa: F811
    say(client, headers, "🙂 This is it, I arrive.", mistake())

    card = deck(client, headers)["cards"][0]

    # The emoji is two UTF-16 code units: the page's slice() finds "I arrive"
    sentence = card["sentence"].encode("utf-16-le")
    assert sentence[card["mark_start"] * 2 : card["mark_end"] * 2].decode("utf-16-le") == "I arrive"


def test_the_deck_stops_at_the_daily_limit(client, headers, interview):  # noqa: F811
    for index in range(CARDS_PER_DAY + 2):
        # More messages than the per-minute message limit lets through
        message_limiter.clear()
        say(client, headers, f"Yesterday I arrive {index}.", mistake(f"I arrive {index}", f"I arrived {index}"))

    body = deck(client, headers)
    assert (len(body["cards"]), body["over_limit"]) == (CARDS_PER_DAY, 2)

    for card in body["cards"]:
        assert answer(client, headers, card["error_id"], "no idea").status_code == 200
    after = deck(client, headers)
    assert (after["cards"], after["answered_today"], after["over_limit"]) == ([], CARDS_PER_DAY, 2)


def test_the_days_follow_the_players_time_zone(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    zone_headers = {**headers, "X-Time-Zone": "Pacific/Kiritimati"}

    body = answer(client, zone_headers, card["error_id"], "I arrived").json()

    local_today = today_in(ZoneInfo("Pacific/Kiritimati"))
    assert date.fromisoformat(body["due_on"]) == local_today + timedelta(days=REVIEW_INTERVALS_DAYS[0])


def test_reviews_never_change_the_skill_scores(client, headers, interview):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    before = client.get(f"{LEARNING}/skills", headers=headers).json()
    card = deck(client, headers)["cards"][0]
    assert answer(client, headers, card["error_id"], "I arrived").json()["correct"] is True

    assert client.get(f"{LEARNING}/skills", headers=headers).json() == before


def test_resetting_the_game_empties_the_deck(client, headers, interview, db_session):  # noqa: F811
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    answer(client, headers, card["error_id"], "I arrived")

    assert client.post("/api/player/reset", headers=headers).status_code == 200

    assert deck(client, headers)["answered_today"] == 0
    assert db_session.scalar(select(func.count()).select_from(ReviewCard)) == 0


def test_an_answer_that_meets_a_newer_answer_to_the_same_card_is_refused(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """Another answer to the card is stored between reading the card and writing this one: the other
    answer stays as it was stored, and this one is refused."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    assert answer(client, headers, card["error_id"], "I arrive").status_code == 200
    row = db_session.scalar(select(ReviewCard))
    # The card is due again today, as if the wrong answer had been yesterday
    row.due_on = today_in()
    row.last_reviewed_on = today_in() - timedelta(days=1)
    db_session.commit()

    real_next_state = review_service.next_state

    def next_state_after_another_answer(state, correct, today):
        # The other answer, a wrong one, is stored and committed as another request would do it
        other = real_next_state(state, False, today)
        db_session.execute(
            update(ReviewCard).values(
                streak=other.streak,
                due_on=other.due_on,
                last_reviewed_on=other.last_reviewed_on,
                reviews=other.reviews,
                correct_reviews=other.correct_reviews,
            )
        )
        db_session.commit()
        return real_next_state(state, correct, today)

    monkeypatch.setattr(review_service, "next_state", next_state_after_another_answer)
    # This answer is right, so its state would differ from the stored wrong one
    assert answer(client, headers, card["error_id"], "I arrived").status_code == 409

    db_session.expire_all()
    stored = db_session.scalar(select(ReviewCard))
    assert (stored.reviews, stored.correct_reviews, stored.streak, stored.last_reviewed_on, stored.due_on) == (
        2, 0, 0, today_in(), today_in() + timedelta(days=1),
    )


def test_two_first_answers_to_a_new_card_store_one_row(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """Another first answer creates the card while this one is being checked: 409, one row, the
    other answer's."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    user_id = db_session.scalar(select(LanguageError.user_id))
    key = review_service.card_key("past_simple", "I arrive", "I arrived")
    real_next_state = review_service.next_state

    def next_state_after_another_first_answer(state, correct, today):
        db_session.add(ReviewCard(user_id=user_id, card_key=key, streak=0, due_on=today + timedelta(days=1),
                                  last_reviewed_on=today, reviews=1, correct_reviews=0))
        db_session.commit()
        return real_next_state(state, correct, today)

    monkeypatch.setattr(review_service, "next_state", next_state_after_another_first_answer)
    assert answer(client, headers, card["error_id"], "I arrived").status_code == 409

    db_session.expire_all()
    rows = db_session.scalars(select(ReviewCard)).all()
    assert [(row.reviews, row.correct_reviews) for row in rows] == [(1, 0)]


def test_an_answer_cannot_bring_a_card_back_after_a_reset(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """The game is reset after the answer read the deck: the reset stays, no review row is written."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    real_next_state = review_service.next_state

    def next_state_after_a_reset(state, correct, today):
        db_session.execute(delete(LanguageError))
        db_session.commit()
        return real_next_state(state, correct, today)

    monkeypatch.setattr(review_service, "next_state", next_state_after_a_reset)

    assert answer(client, headers, card["error_id"], "I arrived").status_code == 409
    assert db_session.scalar(select(func.count()).select_from(ReviewCard)) == 0
    assert db_session.scalar(select(func.count()).select_from(LanguageError)) == 0


def test_a_new_mistake_with_a_reused_id_does_not_revive_the_old_card(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """After a reset a new mistake may get the old row id (SQLite reuses ids): the old card's
    answer must still not be stored (GPT review, round 2)."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    real_next_state = review_service.next_state

    def next_state_after_a_reset_and_a_new_mistake(state, correct, today):
        db_session.execute(
            update(LanguageError).values(category="prepositions", original="in Monday", corrected="on Monday")
        )
        db_session.commit()
        return real_next_state(state, correct, today)

    monkeypatch.setattr(review_service, "next_state", next_state_after_a_reset_and_a_new_mistake)

    assert answer(client, headers, card["error_id"], "I arrived").status_code == 409
    assert db_session.scalar(select(func.count()).select_from(ReviewCard)) == 0


def test_the_same_mistake_made_again_after_a_reset_does_not_take_the_old_id(client, headers, interview, db_session, monkeypatch):  # noqa: F811
    """After a reset the player makes the very same mistake again: the new row gets a new id, so an
    answer read before the reset finds nothing and writes nothing (GPT review, round 3)."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    card = deck(client, headers)["cards"][0]
    old = db_session.scalar(select(LanguageError))
    copy = {name: getattr(old, name) for name in ("user_id", "message_id", "category", "original", "corrected", "explanation")}
    real_next_state = review_service.next_state

    def next_state_after_a_reset_and_the_same_mistake(state, correct, today):
        db_session.execute(delete(LanguageError))
        db_session.commit()
        db_session.add(LanguageError(**copy))
        db_session.commit()
        return real_next_state(state, correct, today)

    monkeypatch.setattr(review_service, "next_state", next_state_after_a_reset_and_the_same_mistake)

    assert answer(client, headers, card["error_id"], "I arrived").status_code == 409
    assert db_session.scalar(select(LanguageError.id)) != card["error_id"]
    assert db_session.scalar(select(func.count()).select_from(ReviewCard)) == 0


def test_a_mistake_row_pointing_at_another_players_message_is_never_shown(client, headers, interview, db_session):  # noqa: F811
    """Only rows whose message belongs to the player's own quest make cards (GPT review, round 1)."""
    say(client, headers, "Yesterday I arrive in London.", mistake())
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code == 201
    other_id = db_session.scalar(select(User.id).where(User.email == OTHER_EMAIL))
    message_id = db_session.scalar(select(LanguageError.message_id))
    db_session.add(
        LanguageError(
            user_id=other_id,
            message_id=message_id,
            category="past_simple",
            original="I arrive",
            corrected="I arrived",
            explanation="Kısa açıklama.",
        )
    )
    db_session.commit()
    stray = db_session.scalar(select(LanguageError.id).where(LanguageError.user_id == other_id))

    assert deck(client, other)["cards"] == []
    assert answer(client, other, stray, "I arrived").status_code == 404


# --- My words ---------------------------------------------------------------------------------


def test_my_words_are_the_london_notes_of_the_quests_played(client, headers, interview, db_session):  # noqa: F811
    body = client.get(f"{LEARNING}/words", headers=headers).json()

    # Meet Your Neighbour was finished before the interview started; nothing else was played
    assert [quest["quest_title"] for quest in body["quests"]] == ["Meet Your Neighbour", interview.title]
    interview_words = next(quest for quest in body["quests"] if quest["quest_id"] == interview.id)
    assert interview_words["notes"] == interview.culture_notes
    assert interview_words["chapter_title"]
    assert interview_words["location_name"]


def test_a_new_player_has_no_words_yet(client, headers):  # noqa: F811
    assert client.get(f"{LEARNING}/words", headers=headers).json() == {"quests": []}


# --- rule cards -------------------------------------------------------------------------------


def test_there_is_a_rule_card_with_two_examples_for_every_skill(client, headers):  # noqa: F811
    body = client.get(f"{LEARNING}/rules", headers=headers).json()

    assert [rule["category"] for rule in body["rules"]] == [skill.value for skill in SkillCategory]
    for rule in body["rules"]:
        assert rule["title"] and rule["rule"] and rule["rule_tr"]
        assert len(rule["examples"]) == 2
        assert all(example["wrong"] != example["right"] for example in rule["examples"])


def test_the_rules_file_is_valid_content():
    assert len(load_rules()) == len(SkillCategory)
