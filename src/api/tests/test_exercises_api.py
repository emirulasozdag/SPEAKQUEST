"""/api/exercises (#176): rounds, answers, and what they must never change."""

from types import SimpleNamespace

import pytest
from sqlalchemy import func, null, select, update
from sqlalchemy.exc import IntegrityError

from app.content.exercise_bank import EXERCISES_PER_LEVEL, ExerciseBank, MatchExercise, OrderExercise, load_exercises
from app.engines.categories import SkillCategory
from app.engines.exercises import ANSWER_MAX_CHARS, PAIR_MARK, ROUND_SIZE, ExerciseType, words_of
from app.engines.review import find_mistake, utf16_span
from app.models import Base
from app.models import exercise as exercise_model
from app.models.exercise import ExerciseAnswer, ExerciseRound
from app.models.player import ExplanationLanguage, PlayerProfile
from app.models.user import User
from app.schemas.exercises import _result
from app.services import exercises as exercise_service
from app.services.users import remove_account
from tests.test_dialogue_message import EMAIL, headers, seeded  # noqa: F401  (fixtures)
from tests.test_player_profile import VALID_PROFILE, login_headers

OPTIONS = "/api/exercises/options"
ROUNDS = "/api/exercises/rounds"
OTHER_EMAIL = "someone-else@example.com"
BANK = load_exercises()
BY_ID = {exercise.id: exercise for exercise in BANK.by_key.values()}
WRONG = "zzz"


def start(client, headers, **choice) -> dict:  # noqa: F811
    response = client.post(ROUNDS, json=choice, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def answer(client, headers, round_id: int, exercise_id: str, text: str):  # noqa: F811
    return client.post(f"{ROUNDS}/{round_id}/answers", json={"exercise_id": exercise_id, "answer": text}, headers=headers)


def play(client, headers, round_out: dict, wrong: int = 0) -> dict:  # noqa: F811
    """Answer every exercise of the round, the first `wrong` of them wrong."""
    for number, exercise in enumerate(round_out["exercises"]):
        text = WRONG if number < wrong else BY_ID[exercise["id"]].answer
        response = answer(client, headers, round_out["id"], exercise["id"], text)
        assert response.status_code == 200, response.text
    return response.json()


def rows(db_session, model) -> int:
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(model))


# --- what can be practised ----------------------------------------------------------------------


def test_the_options_list_the_open_skills_and_suggest_the_players_level(client, headers):  # noqa: F811
    data = client.get(OPTIONS, headers=headers).json()

    assert [skill["category"] for skill in data["skills"]] == [skill.value for skill in BANK.skills]
    assert data["suggested_level"] == VALID_PROFILE["english_level"]
    assert data["suggested_category"] in [skill["category"] for skill in data["skills"]]
    assert data["open_round_id"] is None and data["round_size"] == ROUND_SIZE
    for level in data["skills"][0]["levels"]:
        assert (level["total"], level["tried"], level["known"]) == (EXERCISES_PER_LEVEL, 0, 0)


def test_the_options_count_what_the_player_tried_and_knows(client, headers):  # noqa: F811
    play(client, headers, start(client, headers, category="present_simple", level="B1"), wrong=3)

    levels = {level["level"]: level for level in client.get(OPTIONS, headers=headers).json()["skills"][0]["levels"]}

    assert (levels["B1"]["tried"], levels["B1"]["known"]) == (10, 7)
    assert (levels["A1"]["tried"], levels["A1"]["known"]) == (0, 0)


def test_without_a_character_there_is_nothing_to_practise(client):
    account = login_headers(client, OTHER_EMAIL)

    assert client.get(OPTIONS, headers=account).status_code == 409
    assert client.post(ROUNDS, json={}, headers=account).status_code == 409


# --- a round ------------------------------------------------------------------------------------


def test_a_round_without_a_choice_uses_the_suggestion(client, headers):  # noqa: F811
    options = client.get(OPTIONS, headers=headers).json()

    data = start(client, headers)

    assert (data["category"], data["level"]) == (options["suggested_category"], options["suggested_level"])
    assert (data["status"], data["total"], data["answered"], data["correct"]) == ("active", ROUND_SIZE, 0, 0)
    assert client.get(OPTIONS, headers=headers).json()["open_round_id"] == data["id"]


def test_the_suggestion_is_the_first_target_that_has_exercises(client, headers, monkeypatch):  # noqa: F811
    texts = {level: BANK.sets[SkillCategory.PRESENT_SIMPLE, level] for _, level in BANK.sets}
    two = {(skill, level): texts[level] for skill in ("present_simple", "prepositions") for level in texts}
    monkeypatch.setattr(exercise_service, "exercise_bank", lambda: ExerciseBank(two))
    for order, expected in (
        (["vocabulary_usage", "prepositions", "present_simple"], "prepositions"),
        (["present_simple", "prepositions"], "present_simple"),
    ):
        targets = [SimpleNamespace(category=SkillCategory(name)) for name in order]
        monkeypatch.setattr(exercise_service, "get_learning_targets", lambda *args, targets=targets: targets)
        assert client.get(OPTIONS, headers=headers).json()["suggested_category"] == expected


def test_nothing_the_page_knows_gives_the_answer_away(client, headers, db_session, monkeypatch):  # noqa: F811
    """The right option comes first in the files, and the stored key is made from the right answer:
    neither the order nor the ids the page gets may be worked out from them."""
    kinds = {kind: [e for e in BANK.sets["present_simple", "A1"] if e.type == kind] for kind in ExerciseType}
    picked = [exercise for exercises in kinds.values() for exercise in exercises[:2]]
    assert len(picked) == ROUND_SIZE
    monkeypatch.setattr(exercise_service, "pick_round", lambda *args: [BANK.keys[e.id] for e in picked])
    # Three fixed secrets, so the orders below do not depend on luck
    fixed = iter(number * 32 for number in "123")
    monkeypatch.setattr(exercise_model, "secrets", SimpleNamespace(token_hex=lambda size: next(fixed)))
    orders = []
    for _ in range(3):
        data = start(client, headers, category="present_simple", level="A1")
        round_page = client.get(f"{ROUNDS}/{data['id']}", headers=headers)
        # An answer is stored with the key as well
        answer(client, headers, data["id"], picked[0].id, WRONG)
        exported = client.get("/api/player/export", headers=headers)
        assert round_page.json() == data and exported.status_code == 200
        assert [shown["id"] for shown in data["exercises"]] == [exercise.id for exercise in picked]
        assert exported.json()["exercise_rounds"][-1]["exercise_ids"] == [exercise.id for exercise in picked]
        assert exported.json()["exercise_answers"][-1]["exercise_id"] == picked[0].id
        for secret in ["shuffle_key", *db_session.scalars(select(ExerciseRound.shuffle_key)), *BANK.by_key]:
            assert secret not in round_page.text and secret not in exported.text
        choices = [shown["options"] for shown in data["exercises"] if shown["type"] == "choice"]
        mixed = [shown["words"] for shown in data["exercises"] if shown["type"] == "order"]
        matches = [shown["partners"] for shown in data["exercises"] if shown["type"] == "match"]
        assert len(choices) == len(mixed) == len(matches) == 2
        orders.append((choices, mixed, matches))
        client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)
    # The same exercises in another round of the same player come in another order
    for first, second, third in zip(*orders, strict=True):
        assert first != second != third != first
    # The first option of the files, the right one, does not stay first
    assert any(options[0] != exercise.answer for choices, *_ in orders for options, exercise in zip(choices, picked))


def test_every_round_has_its_own_secret(client, headers, db_session):  # noqa: F811
    for _ in range(3):
        client.post(f"{ROUNDS}/{start(client, headers)['id']}/finish", headers=headers)
    keys = db_session.scalars(select(ExerciseRound.shuffle_key)).all()
    assert len(set(keys)) == 3 and all(len(key) == 32 for key in keys)


def test_the_right_answers_are_not_sent_before_the_player_answers(client, headers):  # noqa: F811
    for level in ("A1", "A2", "B1", "B2"):
        data = start(client, headers, category="present_simple", level=level)
        for shown in data["exercises"]:
            exercise = BY_ID[shown["id"]]
            assert shown["result"] is None
            assert not {"answer", "also", "explanation", "explanation_tr", "distractors"} & shown.keys()
            if isinstance(exercise, OrderExercise):
                assert shown["sentence"] is None
                assert not exercise.accepts(" ".join(shown["words"]))
            elif isinstance(exercise, MatchExercise):
                assert (shown["sentence"], shown["items"]) == (None, exercise.items)
                assert sorted(shown["partners"]) == sorted(exercise.partners)
            else:
                assert shown["sentence"] == exercise.sentence
                assert shown["hint"] == getattr(exercise, "hint", None)
                assert shown["mistake"] == getattr(exercise, "mistake", None)
                marked = shown["sentence"][shown["mark_start"] : shown["mark_end"]] if shown["mistake"] else None
                assert marked == shown["mistake"]
                assert sorted(shown["options"]) == sorted(getattr(exercise, "options", []))
        client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)


def test_an_answer_comes_back_with_its_result_only(client, headers):  # noqa: F811
    data = start(client, headers, category="present_simple", level="A2")
    first, second = data["exercises"][:2]
    exercise = BY_ID[first["id"]]

    after = answer(client, headers, data["id"], first["id"], f"  {exercise.answer} ").json()

    assert after["exercises"][0]["result"] == {
        "correct": True,
        "answer": exercise.answer,
        "right_answer": exercise.answer,
        "right_sentence": exercise.solution,
        "player_sentence": exercise.solution if isinstance(exercise, OrderExercise) else None,
        "pairs": [
            {"item": pair.item, "partner": pair.partner, "chosen": pair.partner, "correct": True}
            for pair in getattr(exercise, "pairs", [])
        ],
        "explanation": exercise.explanation_tr,
        "explanation_language": "tr",
    }
    assert after["exercises"][1] == second
    assert (after["answered"], after["correct"], after["status"]) == (1, 1, "active")


def test_a_wrong_answer_shows_the_right_one(client, headers):  # noqa: F811
    data = start(client, headers)
    name = data["exercises"][0]["id"]

    result = answer(client, headers, data["id"], name, WRONG).json()["exercises"][0]["result"]

    assert (result["correct"], result["answer"], result["right_answer"]) == (False, WRONG, BY_ID[name].answer)


def matching_round(client, headers, monkeypatch, skill="vocabulary_usage", level="A2") -> tuple[dict, list]:  # noqa: F811
    """A round of the five matching exercises of a skill and a level (#185)."""
    picked = [exercise for exercise in BANK.sets[skill, level] if isinstance(exercise, MatchExercise)]
    monkeypatch.setattr(exercise_service, "pick_round", lambda *args: [BANK.keys[exercise.id] for exercise in picked])
    return start(client, headers, category=skill, level=level), picked


# The places of the partners in the file, as the rounds with the keys "111…", "222…" and "333…" show
# them: one row for every question. A place that stays is luck, and is not avoided.
MIXED = [
    [(1, 2, 0, 3, 4), (2, 4, 1, 0, 3), (1, 0, 3, 2, 4), (3, 2, 0, 1, 4), (3, 1, 4, 0, 2)],
    [(4, 3, 0, 1, 2), (4, 0, 3, 2, 1), (3, 4, 1, 0, 2), (4, 1, 2, 0, 3), (1, 4, 2, 3, 0)],
    [(0, 3, 1, 4, 2), (3, 1, 4, 0, 2), (1, 2, 0, 3, 4), (2, 1, 0, 4, 3), (0, 4, 3, 1, 2)],
]


def test_a_matching_question_says_nothing_about_its_pairs(client, headers, monkeypatch):  # noqa: F811
    orders = []
    fixed = iter(number * 32 for number in "123")
    monkeypatch.setattr(exercise_model, "secrets", SimpleNamespace(token_hex=lambda size: next(fixed)))
    for _ in range(3):
        data, picked = matching_round(client, headers, monkeypatch)
        for shown, exercise in zip(data["exercises"], picked, strict=True):
            assert (shown["type"], shown["kind"], shown["items"]) == ("match", exercise.kind, exercise.items)
            assert sorted(shown["partners"]) == sorted(exercise.partners)
            told = {name for name, value in shown.items() if value not in (None, [])}
            assert told == {"id", "type", "kind", "items", "partners"}
        places = [
            tuple(exercise.partners.index(partner) for partner in shown["partners"])
            for shown, exercise in zip(data["exercises"], picked, strict=True)
        ]
        orders.append(places)
        assert client.get(f"{ROUNDS}/{data['id']}", headers=headers).json() == data
        client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)
    assert orders == MIXED


def test_a_wrong_match_says_which_pairs_are_right(client, headers, monkeypatch):  # noqa: F811
    data, (first, second, third, *_) = matching_round(client, headers, monkeypatch)
    one, two, *others = first.partners

    after = answer(client, headers, data["id"], first.id, PAIR_MARK.join([two, one, *others])).json()

    result = after["exercises"][0]["result"]
    assert not result["correct"] and after["correct"] == 0
    assert [(pair["item"], pair["partner"]) for pair in result["pairs"]] == [(pair.item, pair.partner) for pair in first.pairs]
    assert [pair["chosen"] for pair in result["pairs"]] == [two, one, *others]
    assert [pair["correct"] for pair in result["pairs"]] == [False, False, *[True] * len(others)]
    assert result["explanation"] == first.explanation_tr
    assert after["exercises"][1]["result"] is None

    # One partner everywhere is no way to collect right pairs, and nonsense is just wrong
    after = answer(client, headers, data["id"], second.id, PAIR_MARK.join([second.partners[0]] * len(second.pairs))).json()
    assert [pair["correct"] for pair in after["exercises"][1]["result"]["pairs"]] == [True] + [False] * (len(second.pairs) - 1)
    assert not after["exercises"][1]["result"]["correct"]
    after = answer(client, headers, data["id"], third.id, WRONG).json()
    assert {pair["chosen"] for pair in after["exercises"][2]["result"]["pairs"]} == {None}
    assert after["correct"] == 0


def test_a_right_match_counts_like_every_other_answer(client, headers, monkeypatch):  # noqa: F811
    data, picked = matching_round(client, headers, monkeypatch, "question_formation", "B1")

    done = play(client, headers, data)

    assert (done["status"], done["correct"], done["total"]) == ("finished", len(picked), len(picked))
    assert all(pair["correct"] for shown in done["exercises"] for pair in shown["result"]["pairs"])


def test_the_explanation_is_in_the_players_language(client, headers, db_session):  # noqa: F811
    db_session.execute(update(PlayerProfile).values(explanation_language="en"))
    db_session.commit()
    data = start(client, headers)
    name = data["exercises"][0]["id"]

    result = answer(client, headers, data["id"], name, WRONG).json()["exercises"][0]["result"]

    assert (result["explanation"], result["explanation_language"]) == (BY_ID[name].explanation, "en")


def test_a_round_goes_on_after_a_reload(client, headers):  # noqa: F811
    data = start(client, headers)
    after = answer(client, headers, data["id"], data["exercises"][4]["id"], WRONG).json()

    assert client.get(f"{ROUNDS}/{data['id']}", headers=headers).json() == after


def test_the_last_answer_ends_the_round(client, headers):  # noqa: F811
    data = play(client, headers, start(client, headers), wrong=4)

    assert (data["status"], data["answered"], data["correct"]) == ("finished", 10, 6)
    assert data["finished_at"] is not None
    assert client.get(OPTIONS, headers=headers).json()["open_round_id"] is None
    assert client.get(f"{ROUNDS}/{data['id']}", headers=headers).json() == data


def test_the_first_answer_counts(client, headers, db_session):  # noqa: F811
    """A page that lost the connection sends the answer again and gets the stored result."""
    data = start(client, headers)
    name = data["exercises"][0]["id"]
    first = answer(client, headers, data["id"], name, WRONG).json()

    again = answer(client, headers, data["id"], name, BY_ID[name].answer)

    assert again.status_code == 200 and again.json() == first
    assert rows(db_session, ExerciseAnswer) == 1


def test_the_last_answer_sent_again_after_the_round_ended_is_no_error(client, headers):  # noqa: F811
    data = play(client, headers, start(client, headers))

    again = answer(client, headers, data["id"], data["exercises"][-1]["id"], WRONG)

    assert again.status_code == 200 and again.json() == data


def test_the_player_can_end_a_round_early(client, headers):  # noqa: F811
    data = start(client, headers)
    answer(client, headers, data["id"], data["exercises"][0]["id"], WRONG)

    ended = client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)
    again = client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)

    assert ended.status_code == again.status_code == 200
    assert (ended.json()["status"], ended.json()["answered"]) == ("finished", 1)
    assert again.json() == ended.json()
    # The exercises that were not answered keep their secret
    assert [exercise["result"] is None for exercise in ended.json()["exercises"]] == [False] + [True] * 9
    late = answer(client, headers, data["id"], data["exercises"][1]["id"], WRONG)
    assert late.status_code == 409


def test_only_one_round_is_open_at_a_time(client, headers, db_session):  # noqa: F811
    data = start(client, headers)

    refused = client.post(ROUNDS, json={}, headers=headers)

    assert refused.status_code == 409 and "already in a round" in refused.json()["detail"]
    client.post(f"{ROUNDS}/{data['id']}/finish", headers=headers)
    assert start(client, headers)["id"] != data["id"]
    assert rows(db_session, ExerciseRound) == 2


def test_a_round_opened_at_the_same_moment_is_refused_by_the_database(client, headers, monkeypatch):  # noqa: F811
    start(client, headers)
    # As if this request had looked just before the other one stored its round
    monkeypatch.setattr(exercise_service, "_active_round", lambda db, user_id: None)

    assert client.post(ROUNDS, json={}, headers=headers).status_code == 409


def test_another_error_of_the_database_is_not_taken_for_a_second_request(client, headers, db_session, monkeypatch):  # noqa: F811
    me = db_session.scalar(select(User.id).where(User.email == EMAIL))
    data = start(client, headers)
    name = data["exercises"][0]["id"]

    # A value that breaks another rule of the table: no answer is stored, so it must not look like one
    monkeypatch.setattr(type(BY_ID[name]), "accepts", lambda self, text: None)
    with pytest.raises(IntegrityError):
        exercise_service.answer_exercise(db_session, me, data["id"], name, "is")
    db_session.rollback()

    exercise_service.finish_round(db_session, me, data["id"])
    monkeypatch.setattr(exercise_service, "pick_round", lambda *args: null())
    with pytest.raises(IntegrityError):
        exercise_service.start_round(db_session, me)
    db_session.rollback()
    assert (rows(db_session, ExerciseAnswer), rows(db_session, ExerciseRound)) == (0, 1)


def test_a_skill_without_exercises_is_refused(client, headers, monkeypatch):  # noqa: F811
    only = {key: value for key, value in BANK.sets.items() if key[0] == "present_simple"}
    monkeypatch.setattr(exercise_service, "exercise_bank", lambda: ExerciseBank(only))

    refused = client.post(ROUNDS, json={"category": "prepositions"}, headers=headers)

    assert refused.status_code == 409 and "no exercises" in refused.json()["detail"]
    assert start(client, headers)["category"] == "present_simple"


def test_new_exercises_come_before_the_ones_already_answered(client, headers):  # noqa: F811
    seen = []
    for _ in range(3):
        seen += [exercise["id"] for exercise in play(client, headers, start(client, headers), wrong=2)["exercises"]]

    assert len(set(seen)) == 3 * ROUND_SIZE
    # The new ones that are left, and then the first of the six wrong ones
    wrong = [name for number in range(3) for name in seen[number * 10 : number * 10 + 2]]
    fourth = {exercise["id"] for exercise in start(client, headers)["exercises"]}
    left = EXERCISES_PER_LEVEL - len(seen)
    assert len(fourth - set(seen)) == left == 5
    assert fourth & set(seen) == set(wrong[: ROUND_SIZE - left])


def test_the_latest_answer_to_an_exercise_decides_what_the_player_knows(client, headers):  # noqa: F811
    for _ in range(3):
        play(client, headers, start(client, headers, category="present_simple", level="A2"), wrong=ROUND_SIZE)

    def known() -> int:
        return client.get(OPTIONS, headers=headers).json()["skills"][0]["levels"][1]["known"]

    assert known() == 0

    play(client, headers, start(client, headers, category="present_simple", level="A2"))

    assert known() == ROUND_SIZE


# --- refused requests ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["", "   ", "x" * (ANSWER_MAX_CHARS + 1)])
def test_an_empty_or_too_long_answer_is_refused_and_not_stored(client, headers, db_session, text):  # noqa: F811
    data = start(client, headers)

    assert answer(client, headers, data["id"], data["exercises"][0]["id"], text).status_code == 422
    assert rows(db_session, ExerciseAnswer) == 0


@pytest.mark.parametrize("text", ["is\x00", "\x1bis"])
def test_an_answer_the_database_cannot_store_is_refused(client, headers, text):  # noqa: F811
    """PostgreSQL has no character number 0; the round goes on after it."""
    data = start(client, headers)
    name = data["exercises"][0]["id"]

    refused = answer(client, headers, data["id"], name, text)

    assert refused.status_code == 422 and "Type it again" in refused.json()["detail"]
    assert answer(client, headers, data["id"], name, WRONG).json()["answered"] == 1


def test_an_exercise_of_another_round_is_refused(client, headers, db_session):  # noqa: F811
    data = start(client, headers, category="present_simple", level="A1")
    other = BANK.sets["present_simple", "B2"][0]

    assert answer(client, headers, data["id"], other.id, other.answer).status_code == 404
    assert answer(client, headers, data["id"], "no_such_exercise", "is").status_code == 404
    assert rows(db_session, ExerciseAnswer) == 0


def test_an_unknown_skill_or_level_is_refused(client, headers):  # noqa: F811
    assert client.post(ROUNDS, json={"category": "cooking"}, headers=headers).status_code == 422
    assert client.post(ROUNDS, json={"level": "C2"}, headers=headers).status_code == 422


def test_a_round_belongs_to_its_player(client, headers, db_session):  # noqa: F811
    data = start(client, headers)
    other = login_headers(client, OTHER_EMAIL)
    client.put("/api/player/profile", json=VALID_PROFILE, headers=other)
    name = data["exercises"][0]["id"]

    assert client.get(f"{ROUNDS}/{data['id']}", headers=other).status_code == 404
    assert answer(client, other, data["id"], name, "is").status_code == 404
    assert client.post(f"{ROUNDS}/{data['id']}/finish", headers=other).status_code == 404
    assert client.get(OPTIONS, headers=other).json()["open_round_id"] is None
    assert rows(db_session, ExerciseAnswer) == 0
    assert start(client, other)["id"] != data["id"]


def use_edited(monkeypatch, changes: dict[str, dict]) -> None:
    """The exercise files after an update: these fields of these exercises are different."""

    def edited(exercise):
        change = changes.get(exercise.id, {})
        if isinstance(exercise, MatchExercise) and "answer" in change:
            # Its answer is made from the pairs, so another one needs another pair
            change = {"pairs": [exercise.pairs[0].model_copy(update={"partner": change["answer"]}), *exercise.pairs[1:]]}
        return exercise.model_copy(update=change)

    sets = {key: tuple(edited(exercise) for exercise in exercises) for key, exercises in BANK.sets.items()}
    bank = ExerciseBank(sets)
    monkeypatch.setattr(exercise_service, "exercise_bank", lambda: bank)


@pytest.mark.parametrize("answered", [ROUND_SIZE - 1, 0])
def test_a_round_whose_open_questions_all_changed_is_over(client, headers, db_session, monkeypatch, answered):  # noqa: F811
    data = start(client, headers)
    names = [shown["id"] for shown in data["exercises"]]
    for name in names[:answered]:
        answer(client, headers, data["id"], name, WRONG)
    use_edited(monkeypatch, {name: {"answer": "Something else is here now."} for name in names[answered:]})

    after = client.get(f"{ROUNDS}/{data['id']}", headers=headers).json()

    assert (after["status"], after["answered"], after["total"]) == ("finished", answered, answered)
    assert client.get(OPTIONS, headers=headers).json()["open_round_id"] is None
    # The page is not stuck: a new round opens, and only that one is open
    assert start(client, headers)["status"] == "active"
    db_session.expire_all()
    assert db_session.scalars(select(ExerciseRound.status).order_by(ExerciseRound.id)).all() == ["finished", "active"]


def test_a_changed_question_counts_as_a_new_one(client, headers, monkeypatch):  # noqa: F811
    """The stored result was for another question, so it is not shown next to the new right answer."""
    data = start(client, headers, category="present_simple", level="A1")
    first, second = data["exercises"][:2]
    for shown in (first, second):
        answer(client, headers, data["id"], shown["id"], BY_ID[shown["id"]].answer)

    use_edited(
        monkeypatch, {first["id"]: {"answer": "Something else is here now."}, second["id"]: {"explanation_tr": "Daha iyi."}}
    )

    after = client.get(f"{ROUNDS}/{data['id']}", headers=headers).json()
    assert [shown["id"] for shown in after["exercises"]] == [shown["id"] for shown in data["exercises"][1:]]
    assert after["exercises"][0]["result"]["explanation"] == "Daha iyi."
    level = client.get(OPTIONS, headers=headers).json()["skills"][0]["levels"][0]
    assert (level["level"], level["tried"], level["known"]) == ("A1", 1, 1)


def test_a_round_survives_an_exercise_that_left_the_files(client, headers, db_session):  # noqa: F811
    data = start(client, headers)
    names = [exercise["id"] for exercise in data["exercises"]]
    db_session.execute(update(ExerciseRound).values(exercise_ids=[*[BANK.keys[name] for name in names[:2]], "ps_gone_01"]))
    db_session.commit()

    shorter = client.get(f"{ROUNDS}/{data['id']}", headers=headers).json()

    assert (shorter["total"], [exercise["id"] for exercise in shorter["exercises"]]) == (2, names[:2])
    assert play(client, headers, shorter)["status"] == "finished"


# --- the rest of the game -----------------------------------------------------------------------


def test_exercises_change_nothing_else_in_the_game(client, headers, db_session):  # noqa: F811
    mine = {"exercise_rounds", "exercise_answers"}

    def everything_else() -> dict[str, list]:
        db_session.expire_all()
        return {
            table.name: db_session.execute(select(table)).all()
            for table in Base.metadata.sorted_tables
            if table.name not in mine
        }

    pages = ("/api/learning/skills", "/api/learning/review", "/api/player/badges", "/api/story/state")
    before = everything_else(), [client.get(page, headers=headers).json() for page in pages]

    play(client, headers, start(client, headers), wrong=5)

    assert (everything_else(), [client.get(page, headers=headers).json() for page in pages]) == before


def test_a_reset_and_a_deleted_account_take_the_rounds_with_them(client, headers, db_session):  # noqa: F811
    other = login_headers(client, OTHER_EMAIL)
    client.put("/api/player/profile", json=VALID_PROFILE, headers=other)
    kept = play(client, other, start(client, other))
    old = play(client, headers, start(client, headers))

    assert client.post("/api/player/reset", headers=headers).status_code == 200

    assert client.get(f"{ROUNDS}/{old['id']}", headers=headers).status_code == 404
    levels = client.get(OPTIONS, headers=headers).json()["skills"][0]["levels"]
    assert old["answered"] == ROUND_SIZE and [level["tried"] for level in levels] == [0] * 4
    # An old request of the page never reaches a round opened after the reset
    assert start(client, headers)["id"] > max(old["id"], kept["id"])
    client.post(f"{ROUNDS}/{client.get(OPTIONS, headers=headers).json()['open_round_id']}/finish", headers=headers)
    assert client.get(f"{ROUNDS}/{kept['id']}", headers=other).json() == kept

    start(client, headers)
    remove_account(db_session, db_session.scalar(select(User).where(User.email == EMAIL)))
    assert (rows(db_session, ExerciseRound), rows(db_session, ExerciseAnswer)) == (1, ROUND_SIZE)


def test_the_database_error_of_another_rule_is_not_taken_for_a_second_round(client, headers, db_session):  # noqa: F811
    start(client, headers)
    user_id = db_session.scalar(select(User.id))
    second = {"category": "present_simple", "level": "A1", "status": "active", "exercise_ids": []}
    rule = ("uq_exercise_rounds_one_active_per_user", "exercise_rounds.user_id")
    for row, is_second_round in ((ExerciseRound(user_id=user_id, **second), True), (User(email=EMAIL, password_hash="x"), False)):
        db_session.add(row)
        with pytest.raises(IntegrityError) as caught:
            db_session.flush()
        db_session.rollback()
        assert exercise_service._breaks(caught.value, *rule) is is_second_round


def test_the_marked_words_are_counted_as_the_browser_counts():
    sentence = "\N{GRINNING FACE} He cook lunch."
    assert utf16_span(sentence, find_mistake(sentence, "cook")) == (6, 10)
    assert utf16_span("He cook lunch.", (3, 7)) == (3, 7)


def test_every_right_order_comes_back_as_the_sentence_it_is():
    """The words come without commas: "What time is it do you know?" would teach a mistake."""
    orders = [exercise for exercise in BY_ID.values() if isinstance(exercise, OrderExercise)]
    assert any("," in sentence for exercise in orders for sentence in exercise.also)
    for exercise in orders:
        for sentence in exercise.sentences:
            given = SimpleNamespace(correct=True, answer=" ".join(words_of(sentence)))
            assert _result(exercise, given, ExplanationLanguage.TR).player_sentence == sentence
        wrong = SimpleNamespace(correct=False, answer=WRONG)
        assert _result(exercise, wrong, ExplanationLanguage.TR).player_sentence is None
