"""The history of the exercise workshop (#186): finished rounds, their chart, and rounds of mistakes."""

import random
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, insert, select, update

from app.engines.categories import SkillCategory
from app.engines.exercises import ROUND_SIZE, LastAnswer, pick_mistakes
from app.models.exercise import ExerciseAnswer, ExerciseRound
from app.services import exercises as exercise_service
from tests.test_dialogue_message import headers, seeded  # noqa: F401  (fixtures)
from tests.test_exercises_api import (
    BANK,
    BY_ID,
    OPTIONS,
    OTHER_EMAIL,
    ROUNDS,
    WRONG,
    answer,
    play,
    start,
    use_edited,
)
from tests.test_player_profile import VALID_PROFILE, login_headers

PROGRESS = "/api/exercises/progress"
EMPTY = {"rounds": [], "total": 0, "older": 0}


def history(client, headers, **page) -> dict:  # noqa: F811
    response = client.get(ROUNDS, params=page, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def chart(client, headers) -> dict[str, list[dict]]:  # noqa: F811
    response = client.get(PROGRESS, headers=headers)
    assert response.status_code == 200, response.text
    return {skill["category"]: skill["rounds"] for skill in response.json()["skills"]}


def finish(client, headers, round_id: int) -> None:  # noqa: F811
    assert client.post(f"{ROUNDS}/{round_id}/finish", headers=headers).status_code == 200


# --- the finished rounds ------------------------------------------------------------------------


def test_a_new_player_has_no_history(client, headers):  # noqa: F811
    assert history(client, headers) == EMPTY
    data = client.get(PROGRESS, headers=headers).json()
    assert data["skills"] == [{"category": skill.value, "rounds": []} for skill in SkillCategory]


def test_the_finished_rounds_come_newest_first(client, headers):  # noqa: F811
    first = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=3)
    second = start(client, headers, category="prepositions", level="B1")
    answer(client, headers, second["id"], second["exercises"][0]["id"], WRONG)
    finish(client, headers, second["id"])
    # The open one is no history yet
    start(client, headers, category="present_simple", level="A1")

    data = history(client, headers)

    assert data["total"] == 2
    newest, oldest = data["rounds"]
    assert (newest["id"], newest["category"], newest["level"]) == (second["id"], "prepositions", "B1")
    assert (newest["total"], newest["answered"], newest["correct"]) == (ROUND_SIZE, 1, 0)
    assert (oldest["id"], oldest["category"], oldest["level"]) == (first["id"], "past_simple", "A2")
    assert (oldest["total"], oldest["answered"], oldest["correct"]) == (ROUND_SIZE, ROUND_SIZE, 7)
    assert oldest["finished_at"] == first["finished_at"]


def test_the_history_comes_in_pages(client, headers):  # noqa: F811
    ids = []
    for _ in range(5):
        ids.append(start(client, headers)["id"])
        finish(client, headers, ids[-1])
    ids.reverse()

    pages = [history(client, headers, limit=2)]
    # A round finished between two pages moves nothing: every old one still comes, and only once
    finish(client, headers, start(client, headers)["id"])
    for last in (ids[1], ids[3], ids[4]):
        pages.append(history(client, headers, limit=2, before=last))

    assert [[item["id"] for item in page["rounds"]] for page in pages] == [ids[:2], ids[2:4], ids[4:], []]
    assert [(page["total"], page["older"]) for page in pages] == [(5, 3), (6, 1), (6, 0), (6, 0)]


def copied(row: ExerciseRound) -> dict:
    """What another round needs to be like this one."""
    return {column.name: getattr(row, column.name) for column in ExerciseRound.__table__.columns if column.name != "id"}


@contextmanager
def a_round_ends_around_every_query(db_session, values: dict, when: str = "before_cursor_execute"):
    """Another finished round before (or after) every query for the rounds, as another tab could make one."""
    connection, ended = db_session.connection(), []

    def end_another(conn, cursor, statement, *args) -> None:
        # Not the query for the open round: it comes first and is no part of the history
        if "row_number" in statement or "count(*)" in statement:
            ended.append(statement)
            conn.execute(insert(ExerciseRound).values(values))

    event.listen(connection, when, end_another)
    try:
        yield ended
    finally:
        event.remove(connection, when, end_another)


def test_a_round_that_ends_while_the_page_is_read_leaves_no_other_one_out(client, headers, db_session):  # noqa: F811
    for _ in range(3):
        finish(client, headers, start(client, headers)["id"])
    row = db_session.scalars(select(ExerciseRound)).first()
    copy, user_id = copied(row), row.user_id

    with a_round_ends_around_every_query(db_session, copy) as ended:
        page = exercise_service.get_history(db_session, user_id, limit=3)

    assert ended and page.total > 3
    assert len(page.rounds) + page.older == page.total


def test_a_first_round_that_ends_while_the_empty_page_is_read_is_not_only_counted(client, headers, db_session):  # noqa: F811
    finish(client, headers, start(client, headers)["id"])
    row = db_session.scalars(select(ExerciseRound)).one()
    copy, user_id = copied(row), row.user_id
    db_session.delete(row)
    db_session.flush()

    with a_round_ends_around_every_query(db_session, copy, when="after_cursor_execute") as ended:
        page = exercise_service.get_history(db_session, user_id, limit=3)

    assert ended
    # Finished a moment too late for this page, so it is not in its numbers either
    assert (page.rounds, page.total, page.older) == ((), 0, 0)


@pytest.mark.parametrize("page", [{"limit": 0}, {"limit": 51}, {"before": 0}, {"before": 2**31}])
def test_a_page_that_cannot_be_is_refused(client, headers, page):  # noqa: F811
    assert client.get(ROUNDS, params=page, headers=headers).status_code == 422


def test_an_old_round_can_be_read_again_with_its_answers(client, headers):  # noqa: F811
    done = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=2)
    play(client, headers, start(client, headers, category="past_simple", level="A2"))

    again = client.get(f"{ROUNDS}/{done['id']}", headers=headers).json()

    assert again == done and again["left_out"] == 0
    for number, exercise in enumerate(again["exercises"]):
        right = BY_ID[exercise["id"]]
        assert exercise["result"]["answer"] == (WRONG if number < 2 else right.answer)
        assert exercise["result"]["right_answer"] == right.answer
        assert exercise["result"]["explanation"] in (right.explanation, right.explanation_tr)


def test_the_numbers_stay_when_a_question_changes_later(client, headers, monkeypatch):  # noqa: F811
    done = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=1)
    changed = done["exercises"][1]["id"]
    use_edited(monkeypatch, {changed: {"answer": "something else", "also": []}})

    [item] = history(client, headers)["rounds"]
    opened = client.get(f"{ROUNDS}/{done['id']}", headers=headers).json()

    assert (item["total"], item["answered"], item["correct"]) == (10, 10, 9)
    assert chart(client, headers)["past_simple"][0]["correct"] == 9
    # The page that opens the round can say why it shows fewer questions, with the same result
    assert (opened["total"], opened["left_out"]) == (9, 1)
    assert opened["played"] == {"total": 10, "answered": 10, "correct": 9}
    assert changed not in [exercise["id"] for exercise in opened["exercises"]]


def test_an_answer_stays_counted_when_its_question_changes(client, headers, monkeypatch):  # noqa: F811
    data = start(client, headers, category="past_simple", level="A2")
    only = data["exercises"][0]["id"]
    answer(client, headers, data["id"], only, BY_ID[only].answer)
    finish(client, headers, data["id"])
    use_edited(monkeypatch, {only: {"answer": "something else", "also": []}})

    opened = client.get(f"{ROUNDS}/{data['id']}", headers=headers).json()

    assert (opened["total"], opened["answered"]) == (9, 0)
    assert opened["played"] == {"total": 10, "answered": 1, "correct": 1}


def test_a_round_that_is_over_because_its_questions_changed_is_history(client, headers, db_session, monkeypatch):  # noqa: F811
    data = start(client, headers, category="past_simple", level="A2")
    first, *others = [exercise["id"] for exercise in data["exercises"]]
    answer(client, headers, data["id"], first, BY_ID[first].answer)
    answered_at = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=3)
    db_session.execute(update(ExerciseAnswer).values(answered_at=answered_at))
    db_session.commit()
    use_edited(monkeypatch, {name: {"answer": f"another {name}", "also": []} for name in others})

    def days() -> list[datetime]:
        [item] = history(client, headers)["rounds"]
        [point] = chart(client, headers)["past_simple"]
        opened = client.get(f"{ROUNDS}/{data['id']}", headers=headers).json()
        assert item == point and (item["id"], item["answered"], item["correct"]) == (data["id"], 1, 1)
        return [datetime.fromisoformat(shown["finished_at"]) for shown in (item, opened)]

    # Nobody ended it, so it has the time of its last answer, also when the next round has started
    assert days() == [answered_at, answered_at]
    start(client, headers, category="prepositions", level="A2")
    assert days() == [answered_at, answered_at]


def test_a_round_that_is_over_without_an_answer_has_the_day_it_began(client, headers, db_session, monkeypatch):  # noqa: F811
    data = start(client, headers, category="past_simple", level="A2")
    began = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=3)
    db_session.execute(update(ExerciseRound).values(started_at=began))
    db_session.commit()
    names = [exercise["id"] for exercise in data["exercises"]]
    use_edited(monkeypatch, {name: {"answer": f"another {name}", "also": []} for name in names})

    # Ending it by hand is no later day either
    finish(client, headers, data["id"])

    [item] = history(client, headers)["rounds"]
    assert datetime.fromisoformat(item["finished_at"]) == began


def test_the_times_say_that_they_are_utc(client, headers, db_session):  # noqa: F811
    """SQLite forgets it, and a browser in Istanbul would then show the day before."""
    done = play(client, headers, start(client, headers, category="past_simple", level="A2"))
    late = datetime(2026, 1, 2, 22, 30, tzinfo=timezone.utc)
    db_session.execute(update(ExerciseRound).values(started_at=late, finished_at=late))
    db_session.commit()

    opened = client.get(f"{ROUNDS}/{done['id']}", headers=headers).json()
    [item] = history(client, headers)["rounds"]
    [point] = chart(client, headers)["past_simple"]

    for shown in (opened["started_at"], opened["finished_at"], item["finished_at"], point["finished_at"]):
        assert datetime.fromisoformat(shown) == late


# --- the chart ----------------------------------------------------------------------------------


def test_the_chart_has_the_rounds_of_each_skill_oldest_first(client, headers):  # noqa: F811
    first = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=6)
    other = play(client, headers, start(client, headers, category="prepositions", level="A2"), wrong=1)
    second = play(client, headers, start(client, headers, category="past_simple", level="B1"), wrong=2)
    # Without an answer there is no share of right ones
    finish(client, headers, start(client, headers, category="past_simple", level="B1")["id"])

    points = chart(client, headers)

    assert [(p["id"], p["level"], p["answered"], p["correct"]) for p in points["past_simple"]] == [
        (first["id"], "A2", 10, 4),
        (second["id"], "B1", 10, 8),
    ]
    assert [point["id"] for point in points["prepositions"]] == [other["id"]]
    assert points["present_simple"] == []


def test_the_chart_keeps_the_latest_rounds(client, headers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(exercise_service, "CHART_ROUNDS", 2)
    ids = []
    for _ in range(3):
        data = start(client, headers, category="past_simple", level="A2")
        answer(client, headers, data["id"], data["exercises"][0]["id"], WRONG)
        finish(client, headers, data["id"])
        ids.append(data["id"])
    # Rounds of another skill take none of its places
    other = play(client, headers, start(client, headers, category="prepositions", level="A2"))

    points = chart(client, headers)
    assert [point["id"] for point in points["past_simple"]] == ids[1:]
    assert [point["id"] for point in points["prepositions"]] == [other["id"]]


# --- rounds of mistakes -------------------------------------------------------------------------


def test_mistakes_are_the_exercises_answered_wrong_last_time():
    last = {
        "old": LastAnswer(1, False),
        "right": LastAnswer(2, True),
        "newer": LastAnswer(3, False),
        "newest": LastAnswer(4, False),
    }
    names = ["never", *reversed(last)]

    assert sorted(pick_mistakes(names, last, random.Random(1))) == ["newer", "newest", "old"]
    # Too many: the ones that have waited longest
    assert sorted(pick_mistakes(names, last, random.Random(1), size=2)) == ["newer", "old"]
    assert pick_mistakes(["never", "right"], last, random.Random(1)) == []


def test_a_round_of_mistakes_has_only_what_was_wrong_last_time(client, headers):  # noqa: F811
    done = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=3)
    wrong = {exercise["id"] for exercise in done["exercises"][:3]}

    data = start(client, headers, category="past_simple", level="A2", mistakes=True)

    assert (data["category"], data["level"], data["total"]) == ("past_simple", "A2", 3)
    assert {exercise["id"] for exercise in data["exercises"]} == wrong
    # What is right now is no mistake any more
    play(client, headers, data, wrong=1)
    again = start(client, headers, category="past_simple", level="A2", mistakes=True)
    assert [exercise["id"] for exercise in again["exercises"]] == [data["exercises"][0]["id"]]


def test_without_a_choice_the_mistakes_come_from_where_most_of_them_are(client, headers):  # noqa: F811
    play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=2)
    play(client, headers, start(client, headers, category="prepositions", level="B2"), wrong=4)
    play(client, headers, start(client, headers, category="past_simple", level="B1"), wrong=3)

    for choice, expected in (
        ({}, ("prepositions", "B2", 4)),
        ({"category": "past_simple"}, ("past_simple", "B1", 3)),
        ({"level": "A2"}, ("past_simple", "A2", 2)),
    ):
        data = start(client, headers, mistakes=True, **choice)
        assert (data["category"], data["level"], data["total"]) == expected
        finish(client, headers, data["id"])


def test_without_a_mistake_the_player_is_told_so(client, headers):  # noqa: F811
    refused = client.post(ROUNDS, json={"mistakes": True}, headers=headers)
    assert refused.status_code == 409 and "no mistakes left" in refused.json()["detail"]

    play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=1)
    elsewhere = client.post(ROUNDS, json={"mistakes": True, "category": "prepositions"}, headers=headers)

    assert elsewhere.status_code == 409 and "no mistakes left" in elsewhere.json()["detail"]
    # Nothing was opened by asking
    assert client.get(OPTIONS, headers=headers).json()["open_round_id"] is None


def test_a_round_of_mistakes_waits_for_the_open_round(client, headers):  # noqa: F811
    play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=1)
    start(client, headers)

    refused = client.post(ROUNDS, json={"mistakes": True}, headers=headers)

    assert refused.status_code == 409 and "already in a round" in refused.json()["detail"]


# --- whose history it is ------------------------------------------------------------------------


def test_the_history_is_the_players_own(client, headers):  # noqa: F811
    play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=5)
    other = login_headers(client, OTHER_EMAIL)
    assert client.put("/api/player/profile", json=VALID_PROFILE, headers=other).status_code in (200, 201)

    assert history(client, other) == EMPTY
    assert not any(chart(client, other).values())
    assert client.post(ROUNDS, json={"mistakes": True}, headers=other).status_code == 409


def test_nobody_reads_a_history_without_logging_in(client):
    assert client.get(ROUNDS).status_code == 401
    assert client.get(PROGRESS).status_code == 401


def test_a_reset_empties_the_history(client, headers):  # noqa: F811
    play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=5)

    assert client.post("/api/player/reset", headers=headers).status_code in (200, 204)

    assert history(client, headers) == EMPTY
    assert not any(chart(client, headers).values())
    assert client.post(ROUNDS, json={"mistakes": True}, headers=headers).status_code == 409


def test_a_history_of_exercises_that_are_all_gone_still_has_its_numbers(client, headers, db_session):  # noqa: F811
    done = play(client, headers, start(client, headers, category="past_simple", level="A2"), wrong=4)
    gone = [f"gone_{number}.00000000" for number in range(ROUND_SIZE)]
    db_session.execute(update(ExerciseRound).where(ExerciseRound.id == done["id"]).values(exercise_ids=gone))
    db_session.commit()

    [item] = history(client, headers)["rounds"]
    opened = client.get(f"{ROUNDS}/{done['id']}", headers=headers).json()

    assert (item["answered"], item["correct"]) == (10, 6)
    assert (opened["exercises"], opened["left_out"]) == ([], ROUND_SIZE)
    assert opened["played"] == {"total": ROUND_SIZE, "answered": 10, "correct": 6}
    assert not set(gone) & set(BANK.by_key)
