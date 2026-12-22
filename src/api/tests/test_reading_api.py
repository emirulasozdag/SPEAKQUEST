"""/api/reading (#188): the shelf, a text, an answer, and what they must never change."""

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.content.reading import ReadingBank, ReadingText, Statement, load_reading
from app.models import Base
from app.models.player import EnglishLevel, PlayerProfile
from app.models.reading import ReadingAnswer
from app.services import reading as reading_service
from tests.test_dialogue_message import EMAIL, headers, seeded  # noqa: F401  (fixtures)
from tests.test_player_profile import VALID_PROFILE, login_headers

TEXTS = "/api/reading/texts"
OTHER_EMAIL = "someone-else@example.com"
BANK = load_reading()
OWN_LEVEL = EnglishLevel(VALID_PROFILE["english_level"])
TEXT = BANK.levels[OWN_LEVEL][0]


def shelf(client, headers) -> dict:  # noqa: F811
    response = client.get(TEXTS, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def answer(client, headers, text: ReadingText, question_id: str, choice: str):  # noqa: F811
    return client.post(f"{TEXTS}/{text.id}/answers", json={"question_id": question_id, "answer": choice}, headers=headers)


def right(text: ReadingText, question_id: str) -> str:
    return str(text.by_id[question_id].answer)


def wrong(text: ReadingText, question_id: str) -> str:
    return next(option for option in text.by_id[question_id].options if option != right(text, question_id))


def read(client, headers, text: ReadingText, mistakes: int = 0) -> dict:  # noqa: F811
    for number, name in enumerate(text.by_id):
        response = answer(client, headers, text, name, (wrong if number < mistakes else right)(text, name))
        assert response.status_code == 200, response.text
    return response.json()


def entry(shelf_out: dict, text: ReadingText) -> dict:
    return next(one for one in shelf_out["texts"] if one["id"] == text.id)


def stored(db_session) -> int:
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(ReadingAnswer))


# --- the shelf ----------------------------------------------------------------------------------


def test_the_shelf_has_every_text_and_suggests_one_at_the_players_level(client, headers):  # noqa: F811
    data = shelf(client, headers)

    assert [text["id"] for text in data["texts"]] == [text.id for text in BANK.texts]
    assert (data["level"], data["suggested_id"]) == (OWN_LEVEL, TEXT.id)
    assert {text["status"] for text in data["texts"]} == {"new"}
    assert entry(data, TEXT) == {
        "id": TEXT.id,
        "level": OWN_LEVEL,
        "kind": TEXT.kind,
        "title": TEXT.title,
        "word_count": TEXT.word_count,
        "status": "new",
        "total": len(TEXT.questions),
        "answered": 0,
        "correct": 0,
    }


@pytest.mark.parametrize("level", EnglishLevel)
def test_the_suggestion_follows_the_players_level(client, headers, db_session, level):  # noqa: F811
    db_session.execute(update(PlayerProfile).values(english_level=level.value))
    db_session.commit()

    assert shelf(client, headers)["suggested_id"] == BANK.levels[level][0].id


def test_a_text_that_was_begun_is_suggested_before_a_new_one(client, headers):  # noqa: F811
    begun = BANK.levels[OWN_LEVEL][3]
    other_level = next(text for text in BANK.texts if text.level != OWN_LEVEL)
    answer(client, headers, other_level, "q1", right(other_level, "q1"))
    assert shelf(client, headers)["suggested_id"] == TEXT.id

    answer(client, headers, begun, "q1", wrong(begun, "q1"))

    data = shelf(client, headers)
    assert data["suggested_id"] == begun.id
    assert entry(data, begun) | {"status": "started", "answered": 1, "correct": 0} == entry(data, begun)


def test_a_read_text_is_marked_and_the_next_one_suggested(client, headers):  # noqa: F811
    read(client, headers, TEXT, mistakes=2)

    data = shelf(client, headers)
    total = len(TEXT.questions)
    assert entry(data, TEXT) | {"status": "finished", "answered": total, "correct": total - 2} == entry(data, TEXT)
    assert data["suggested_id"] == BANK.levels[OWN_LEVEL][1].id


def test_after_the_last_text_of_the_level_nothing_is_suggested(client, headers):  # noqa: F811
    for text in BANK.levels[OWN_LEVEL]:
        read(client, headers, text)

    assert shelf(client, headers)["suggested_id"] is None


# --- a text -------------------------------------------------------------------------------------


def test_a_text_comes_in_sentences_with_its_hard_words(client, headers):  # noqa: F811
    for text in BANK.texts:
        data = client.get(f"{TEXTS}/{text.id}", headers=headers).json()
        assert [" ".join(sentences) for sentences in data["paragraphs"]] == text.paragraphs
        flat = [sentence for sentences in data["paragraphs"] for sentence in sentences]
        for word in data["words"]:
            assert word["word"] in flat[word["sentence"]]
            assert word["meaning"] and word["turkish"]


def test_the_right_answers_are_not_sent_before_the_player_answers(client, headers):  # noqa: F811
    for text in BANK.texts:
        response = client.get(f"{TEXTS}/{text.id}", headers=headers)
        data = response.json()
        for shown, question in zip(data["questions"], text.questions, strict=True):
            assert shown.keys() == {"id", "type", "question", "options", "result"}
            assert shown["result"] is None
            assert sorted(shown["options"]) == sorted(question.options)
        # The stored key is made from the right answer too
        assert not [key for key in text.keys.values() if key in response.text]
        assert not [q.note for q in text.questions if getattr(q, "note", None) and q.note in response.text]


def test_an_answer_shows_the_result_of_that_question_only(client, headers):  # noqa: F811
    before = client.get(f"{TEXTS}/{TEXT.id}", headers=headers).json()

    data = answer(client, headers, TEXT, "q1", wrong(TEXT, "q1")).json()

    question = TEXT.by_id["q1"]
    assert data["questions"][0]["result"] == {
        "correct": False,
        "answer": wrong(TEXT, "q1"),
        "right_answer": question.answer,
        "evidence": TEXT.sentences.index(question.evidence),
        "note": None,
        "note_language": "tr",
    }
    assert data["questions"][1:] == before["questions"][1:]
    assert (data["status"], data["answered"], data["correct"]) == ("started", 1, 0)
    assert data.pop("badges_earned") == []
    assert client.get(f"{TEXTS}/{TEXT.id}", headers=headers).json() == data


def test_every_question_of_every_text_can_be_answered_right(client, headers):  # noqa: F811
    for text in BANK.texts:
        data = read(client, headers, text)
        assert (data["status"], data["correct"]) == ("finished", len(text.questions)), text.id
        for shown, question in zip(data["questions"], text.questions, strict=True):
            proof = shown["result"]["evidence"]
            assert (text.sentences[proof] if proof is not None else None) == question.evidence


@pytest.mark.parametrize("language", ["tr", "en"])
def test_the_note_is_in_the_players_language(client, headers, db_session, language):  # noqa: F811
    db_session.execute(update(PlayerProfile).values(explanation_language=language))
    db_session.commit()
    name, question = next((n, q) for n, q in TEXT.by_id.items() if q.answer == Statement.NOT_GIVEN)

    data = answer(client, headers, TEXT, name, "true").json()

    result = next(shown["result"] for shown in data["questions"] if shown["id"] == name)
    assert (result["correct"], result["right_answer"], result["evidence"]) == (False, "not_given", None)
    assert (result["note"], result["note_language"]) == (question.note_tr if language == "tr" else question.note, language)


def test_the_first_answer_counts(client, headers, db_session):  # noqa: F811
    first = answer(client, headers, TEXT, "q1", wrong(TEXT, "q1")).json()

    again = answer(client, headers, TEXT, "q1", right(TEXT, "q1"))

    assert again.status_code == 200 and again.json() == first
    assert stored(db_session) == 1


def test_two_answers_at_the_same_moment_keep_the_first(client, headers, db_session, monkeypatch):  # noqa: F811
    """SQLite has no row lock, so the unique rule decides: the second request sees no answer yet."""
    first = answer(client, headers, TEXT, "q1", wrong(TEXT, "q1")).json()
    real, calls = reading_service._is_answered, []

    def blind_once(view, question_id):
        calls.append(question_id)
        return real(view, question_id) if len(calls) > 1 else False

    monkeypatch.setattr(reading_service, "_is_answered", blind_once)

    assert answer(client, headers, TEXT, "q1", right(TEXT, "q1")).json() == first
    assert len(calls) == 2 and stored(db_session) == 1


def test_another_database_error_is_not_hidden(client, headers, db_session, monkeypatch):  # noqa: F811
    def broken(*args, **kwargs):
        raise IntegrityError("INSERT", {}, Exception("something else"))

    monkeypatch.setattr(reading_service, "ReadingAnswer", ReadingAnswer)
    monkeypatch.setattr(db_session, "flush", broken)
    with pytest.raises(IntegrityError):
        reading_service.answer_question(
            db_session, db_session.scalar(select(PlayerProfile.user_id)), TEXT.id, "q1", right(TEXT, "q1")
        )


def test_a_question_that_was_changed_is_open_again(client, headers, monkeypatch):  # noqa: F811
    read(client, headers, TEXT)
    raw = TEXT.model_dump(mode="json")
    raw["questions"][0]["question"] = "A new question about the text?"
    changed = ReadingText.model_validate(raw)
    bank = ReadingBank({OWN_LEVEL: (changed,)})
    monkeypatch.setattr(reading_service, "reading_bank", lambda: bank)

    data = client.get(f"{TEXTS}/{TEXT.id}", headers=headers).json()

    assert (data["status"], data["answered"]) == ("started", len(TEXT.questions) - 1)
    assert data["questions"][0]["result"] is None
    assert answer(client, headers, changed, "q1", right(changed, "q1")).json()["status"] == "finished"


# --- what is refused ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"question_id": "q1", "answer": "An answer nobody offered"}, 422),
        ({"question_id": "q1", "answer": ""}, 422),
        ({"question_id": "q1", "answer": "x" * 301}, 422),
        ({"question_id": "q99", "answer": "true"}, 404),
        ({"question_id": "q1"}, 422),
    ],
)
def test_a_bad_answer_is_refused_and_not_stored(client, headers, db_session, body, status):  # noqa: F811
    assert client.post(f"{TEXTS}/{TEXT.id}/answers", json=body, headers=headers).status_code == status
    assert stored(db_session) == 0


def test_an_unknown_text_is_not_found(client, headers):  # noqa: F811
    assert client.get(f"{TEXTS}/a1_nothing", headers=headers).status_code == 404
    body = {"question_id": "q1", "answer": "true"}
    assert client.post(f"{TEXTS}/a1_nothing/answers", json=body, headers=headers).status_code == 404


def test_a_login_and_a_character_are_needed(client, db_session):
    body = {"question_id": "q1", "answer": right(TEXT, "q1")}
    calls = [("GET", TEXTS, None), ("GET", f"{TEXTS}/{TEXT.id}", None), ("POST", f"{TEXTS}/{TEXT.id}/answers", body)]
    account = login_headers(client, OTHER_EMAIL)
    for method, url, json in calls:
        assert client.request(method, url, json=json).status_code == 401
        assert client.request(method, url, json=json, headers=account).status_code == 409
    assert stored(db_session) == 0


def test_players_never_see_each_others_answers(client, headers):  # noqa: F811
    read(client, headers, TEXT)
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code == 201

    assert {text["status"] for text in shelf(client, other)["texts"]} == {"new"}
    data = client.get(f"{TEXTS}/{TEXT.id}", headers=other).json()
    assert data["answered"] == 0 and all(question["result"] is None for question in data["questions"])


# --- what stays the same, and what goes ---------------------------------------------------------------


def test_reading_changes_nothing_else_in_the_game(client, headers, db_session):  # noqa: F811
    def everything() -> dict:
        db_session.expire_all()
        # The badge for reading has its own tests below
        own = {"reading_answers", "player_badges"}
        tables = [table for table in Base.metadata.sorted_tables if table.name not in own]
        return {table.name: sorted(map(repr, db_session.execute(select(table)))) for table in tables}

    before = everything()
    pages = ["/api/player/progress", "/api/learning/skills", "/api/story/state"]
    shown = [client.get(page, headers=headers).json() for page in pages]
    streak = client.get("/api/player/badges", headers=headers).json()["streak"]

    for text in BANK.levels[OWN_LEVEL]:
        read(client, headers, text, mistakes=1)

    assert everything() == before
    assert [client.get(page, headers=headers).json() for page in pages] == shown
    assert client.get("/api/player/badges", headers=headers).json()["streak"] == streak


# --- the badge ----------------------------------------------------------------------------------------


def bookworm(client, headers) -> dict:  # noqa: F811
    badges = client.get("/api/player/badges", headers=headers).json()["badges"]
    return next(badge for badge in badges if badge["slug"] == "bookworm")


def test_five_texts_read_well_earn_a_badge_once(client, headers):  # noqa: F811
    texts = BANK.levels[OWN_LEVEL]
    for number, text in enumerate(texts[:4], start=1):
        assert read(client, headers, text, mistakes=1)["badges_earned"] == []
        assert (bookworm(client, headers)["progress"], bookworm(client, headers)["earned"]) == (number, False)

    fifth = read(client, headers, texts[4])
    assert [badge["slug"] for badge in fifth["badges_earned"]] == ["bookworm"]
    assert bookworm(client, headers)["earned"] is True

    # The same answer again, and one more text
    last = list(texts[4].by_id)[-1]
    assert answer(client, headers, texts[4], last, right(texts[4], last)).json()["badges_earned"] == []
    assert read(client, headers, texts[5])["badges_earned"] == []


def test_a_guessed_or_half_read_text_does_not_count_for_the_badge(client, headers):  # noqa: F811
    guessed, half = BANK.levels[OWN_LEVEL][:2]
    read(client, headers, guessed, mistakes=len(guessed.questions) // 2)
    answer(client, headers, half, "q1", right(half, "q1"))

    assert bookworm(client, headers)["progress"] == 0


def test_the_export_has_the_answers_without_the_secret_mark(client, headers):  # noqa: F811
    answer(client, headers, TEXT, "q2", wrong(TEXT, "q2"))

    response = client.get("/api/player/export", headers=headers)

    (row,) = response.json()["reading_answers"]
    assert (row["text_id"], row["text_title"], row["question_id"]) == (TEXT.id, TEXT.title, "q2")
    assert (row["answer"], row["correct"]) == (wrong(TEXT, "q2"), False)
    assert TEXT.keys["q2"] not in response.text


def test_a_reset_and_a_deleted_account_take_the_answers_with_them(client, headers, db_session):  # noqa: F811
    read(client, headers, TEXT)
    assert client.post("/api/player/reset", headers=headers).status_code == 200
    assert stored(db_session) == 0
    assert entry(shelf(client, headers), TEXT)["status"] == "new"

    answer(client, headers, TEXT, "q1", right(TEXT, "q1"))
    deleted = client.request("DELETE", "/api/auth/me", json={"password": "secret-pass"}, headers=headers)
    assert deleted.is_success, deleted.text
    assert stored(db_session) == 0
