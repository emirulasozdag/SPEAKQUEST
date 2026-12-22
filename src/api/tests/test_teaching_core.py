"""What the player is told about their English (#120): the AI's comment and the skills used well,
practice messages, the level test as a starting score, score bands and concrete examples."""

import pytest
from sqlalchemy import select

from app.core.days import today_in
from app.content.schema import load_placement
from app.content.seed import seed_content
from app.engines.categories import SkillCategory
from app.engines.learning import (
    EXAMPLE_MAX_CHARS,
    PLACEMENT_START_SCORES,
    PRIOR_SCORE,
    STRONG_FROM,
    MistakeExample,
    Observation,
    TargetReason,
    choose_practice_focus,
    example_sentence,
    most_improved_skill,
    placement_start_score,
    score_bands,
    skill_score,
    skill_scores,
    skill_status,
)
from app.models.learning import LanguageError, PlacementSkill, SkillObservation
from app.models.player import EnglishLevel
from app.models.quest_progress import QuestProgress
from app.routers.dialogue import message_limiter
from app.services.ai.prompts import build_prompt
from app.services.badges import player_stats
from tests.ai_fakes import job_interview_context, reply_json
from tests.test_dialogue_message import MESSAGE_URL, count, headers, interview, send, use_ai, user_id  # noqa: F401
from tests.test_learning_api import LEARNING, mistake, right, skills_by_category, talk, wrong
from tests.test_player_profile import login_headers

PAST, PREPS = SkillCategory.PAST_SIMPLE, SkillCategory.PREPOSITIONS
TEST = load_placement()


@pytest.fixture(autouse=True)
def seeded(db_session):
    seed_content(db_session)


def history(client, headers, quest) -> list[dict]:  # noqa: F811
    return client.get(f"/api/dialogue/history/{quest.id}", headers=headers).json()["messages"]


def send_practice(client, headers, message: str):  # noqa: F811
    return client.post(MESSAGE_URL, json={"message": message, "practice": True}, headers=headers)


# --- the AI's comment and the skills used well ------------------------------------------------


def test_the_comment_and_the_skills_used_well_are_stored_with_the_message(client, headers, interview):  # noqa: F811
    use_ai(
        reply_json(
            detected_errors=[mistake("past_simple")],
            correctly_used=["vocabulary_usage", "present_simple", "present_simple"],
            feedback="Good answer!",
        )
    )

    turn = send(client, headers, "I go there and I like it.").json()

    assert turn["feedback"] == "Good answer!"
    assert turn["correctly_used"] == ["present_simple", "vocabulary_usage"]
    # Read again after a reload
    _, player, npc = history(client, headers, interview)
    assert (player["feedback"], player["correctly_used"]) == (turn["feedback"], turn["correctly_used"])
    assert player["practice"] is False
    assert (npc["feedback"], npc["correctly_used"], npc["practice"]) == ("", [], False)


def test_a_skill_with_a_mistake_is_never_praised_in_the_same_message(client, headers, interview):  # noqa: F811
    use_ai(reply_json(detected_errors=[mistake("past_simple")], correctly_used=["past_simple", "prepositions"]))

    assert send(client, headers, "I go there on Monday.").json()["correctly_used"] == ["prepositions"]


def test_prepositions_are_not_credited_without_a_preposition(client, headers, interview, db_session):  # noqa: F811
    use_ai(reply_json(detected_errors=[], correctly_used=["past_simple", "prepositions"]))

    turn = send(client, headers, "I arrived two days ago.").json()

    assert turn["correctly_used"] == ["past_simple"]
    assert history(client, headers, interview)[1]["correctly_used"] == ["past_simple"]
    assert db_session.scalars(select(SkillObservation.category)).all() == ["past_simple"]


def test_a_misunderstood_message_keeps_the_reason_but_praises_nothing(client, headers, interview):  # noqa: F811
    reason = "I could not tell when you worked there. For example: 'I worked there last year.'"
    use_ai(reply_json(communication_success=False, correctly_used=["prepositions"], feedback=reason))

    turn = send(client, headers, "Because maybe yes the train.").json()

    assert (turn["feedback"], turn["correctly_used"], turn["corrections"]) == (reason, [], [])
    assert history(client, headers, interview)[1]["feedback"] == reason


def test_the_prompt_asks_why_a_message_was_unclear():
    system = build_prompt(job_interview_context(), "Hello").system

    assert "When communication_success is false, feedback is never empty" in system
    assert "what was unclear" in system and "one example of a clear answer" in system


# --- practice ---------------------------------------------------------------------------------


def test_a_practice_message_changes_no_score(client, headers, interview, db_session):  # noqa: F811
    talk(client, headers, wrong("past_simple"))
    before = client.get(f"{LEARNING}/skills", headers=headers).json()
    use_ai(right("past_simple", "present_simple"))

    turn = send_practice(client, headers, "Last year I worked in a restaurant.").json()

    assert turn["status"] == "ok"
    assert turn["player_message"]["practice"] is True
    assert client.get(f"{LEARNING}/skills", headers=headers).json() == before
    assert count(db_session, SkillObservation) == 1
    assert [m["practice"] for m in history(client, headers, interview)] == [False, False, False, True, False]


def test_a_mistake_in_a_practice_message_is_shown_but_not_scored(client, headers, interview, db_session):  # noqa: F811
    use_ai(wrong("past_simple"))

    turn = send_practice(client, headers, "Last year I work in a restaurant.").json()

    assert len(turn["corrections"]) == 1
    assert len(history(client, headers, interview)[1]["corrections"]) == 1
    assert count(db_session, LanguageError) == 1
    assert count(db_session, SkillObservation) == 0


def test_practice_does_not_push_mistakes_out_of_the_repeat_window(client, headers, interview):  # noqa: F811
    talk(client, headers, *[wrong("prepositions")] * 3)
    use_ai(*[right("prepositions")] * 7)
    for _ in range(7):  # with the three mistakes, the whole rate limit of one window
        assert send_practice(client, headers, "I start on Monday.").status_code == 200
    message_limiter.clear()
    use_ai(right("prepositions"))
    assert send_practice(client, headers, "I start on Monday.").status_code == 200

    assert client.get(f"{LEARNING}/skills", headers=headers).json()["repeated_mistakes"] == ["prepositions"]


def test_practice_still_moves_the_quest_but_is_not_a_clean_message(client, headers, interview, db_session):  # noqa: F811
    goal = interview.objectives[0]["id"]
    use_ai(reply_json(detected_errors=[], objectives_met=[goal]))

    turn = send_practice(client, headers, "I worked in a restaurant.").json()

    assert turn["newly_met"] == [goal]
    stats = player_stats(db_session, user_id(db_session), today_in())
    assert (stats.messages_sent, stats.clean_messages) == (1, 0)


# --- the level test as a starting score -------------------------------------------------------


# right_per_skill value for "every question of this skill right": skills have 2 to 4 questions (#113)
ALL = 99


def take_test(client, headers, right_per_skill: dict[str, int]) -> dict:  # noqa: F811
    """Submits the level test with this many right answers in each skill (ALL: all of them); the others get 0."""
    answers, given = {}, dict.fromkeys(SkillCategory, 0)
    for question in TEST.questions:
        is_right = given[question.skill] < right_per_skill.get(question.skill, 0)
        given[question.skill] += 1
        answers[question.id] = question.answer if is_right else (question.answer + 1) % len(question.options)
    response = client.post("/api/placement/result", json={"answers": answers}, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_the_start_score_stays_near_the_middle():
    assert [placement_start_score(correct, 2) for correct in (0, 1, 2)] == [30, PRIOR_SCORE, 70]
    assert PLACEMENT_START_SCORES[1] < STRONG_FROM  # two questions never make a skill strong


def test_the_level_test_sets_the_start_of_every_skill(client, headers):  # noqa: F811
    # vocabulary_usage has 4 questions (A1, A2, B1, B2): 2 right is the middle
    result = take_test(client, headers, {"past_simple": ALL, "vocabulary_usage": 2})

    assert result["starting_skills"] == [category.value for category in SkillCategory]
    skills = skills_by_category(client, headers)
    assert {name: skill["score"] for name, skill in skills.items()} == {
        "present_simple": 30,
        "past_simple": 70,
        "question_formation": 30,
        "prepositions": 30,
        "vocabulary_usage": 50,
    }
    assert all(skill["from_level_test"] and skill["status"] == "not_practised" for skill in skills.values())


def test_the_level_test_works_before_the_character_exists(client):
    new = login_headers(client, "new@example.com")

    take_test(client, new, {"past_simple": ALL})

    assert skills_by_category(client, new)["past_simple"]["score"] == 70


def test_without_a_level_test_a_skill_starts_in_the_middle(client, headers):  # noqa: F811
    skill = skills_by_category(client, headers)["past_simple"]

    assert (skill["score"], skill["start_score"], skill["from_level_test"]) == (PRIOR_SCORE, PRIOR_SCORE, False)


def test_the_latest_test_counts_until_the_skill_is_practised(client, headers, interview, db_session):  # noqa: F811
    take_test(client, headers, {"past_simple": ALL})
    take_test(client, headers, {"past_simple": 0, "prepositions": ALL})
    assert skills_by_category(client, headers)["past_simple"]["score"] == 30
    talk(client, headers, wrong("past_simple"))
    practised = skills_by_category(client, headers)["past_simple"]
    assert practised["score"] == skill_score([False], start_score=30)

    result = take_test(client, headers, dict.fromkeys(SkillCategory, ALL))

    assert "past_simple" not in result["starting_skills"] and len(result["starting_skills"]) == 4
    skills = skills_by_category(client, headers)
    assert skills["past_simple"] == practised
    assert skills["present_simple"]["score"] == 70
    assert count(db_session, PlacementSkill) == len(SkillCategory)


def test_a_refused_test_saves_nothing(client, headers, db_session):  # noqa: F811
    assert client.post("/api/placement/result", json={"answers": {"nope": 0}}, headers=headers).status_code == 422
    assert count(db_session, PlacementSkill) == 0


def test_the_test_result_belongs_to_one_player_and_goes_with_a_reset(client, headers, db_session):  # noqa: F811
    other = login_headers(client, "other@example.com")
    take_test(client, headers, {"past_simple": ALL})
    take_test(client, other, {"past_simple": 0})
    assert skills_by_category(client, headers)["past_simple"]["score"] == 70
    assert skills_by_category(client, other)["past_simple"]["score"] == 30

    assert client.post("/api/player/reset", headers=headers).status_code == 200

    assert skills_by_category(client, headers)["past_simple"]["score"] == PRIOR_SCORE
    owners = set(db_session.scalars(select(PlacementSkill.user_id)))
    assert len(owners) == 1 and user_id(db_session) not in owners


def test_a_low_test_result_is_the_next_learning_target(client, headers):  # noqa: F811
    take_test(client, headers, {**dict.fromkeys(SkillCategory, ALL), "prepositions": 0})

    target = client.get(f"{LEARNING}/recommendations", headers=headers).json()["target"]

    assert (target["category"], target["reason"], target["score"]) == ("prepositions", "not_practised", 30)


def test_a_low_test_result_does_not_hide_the_players_own_mistakes(client, headers, interview):  # noqa: F811
    take_test(client, headers, {**dict.fromkeys(SkillCategory, 1), "prepositions": 0})
    talk(client, headers, wrong("past_simple"), wrong("past_simple"))

    ranking = client.get(f"{LEARNING}/recommendations", headers=headers).json()["ranking"]

    # Past Simple was just practised (22 + 15), prepositions were only tested (30, ranked as 50)
    assert [(item["category"], item["reason"]) for item in ranking[:2]] == [
        ("past_simple", "weakest_skill"),
        ("prepositions", "not_practised"),
    ]


def test_the_dialogue_focus_stays_on_the_players_own_mistakes_after_a_low_test():
    observations = [Observation(PAST, False, 1), Observation(PAST, False, 2)]
    scores = skill_scores(observations, [2, 1], {**dict.fromkeys(SkillCategory, 50), PREPS: 30})

    focus = choose_practice_focus(scores, EnglishLevel.A2, [SkillCategory.QUESTION_FORMATION])

    assert (focus.category, focus.reason) == (PAST, TargetReason.WEAKEST_SKILL.value)


def test_the_timeline_ends_at_the_current_score_after_a_level_test(client, headers, interview):  # noqa: F811
    take_test(client, headers, {"past_simple": ALL})
    talk(client, headers, right("past_simple"))

    last = client.get(f"{LEARNING}/timeline", headers=headers).json()["points"][-1]

    scores = {item["category"]: item["score"] for item in last["scores"]}
    assert scores["past_simple"] == skills_by_category(client, headers)["past_simple"]["score"]
    assert scores["past_simple"] != skill_score([True])  # it did not start in the middle
    assert scores["prepositions"] is None  # tested but never practised


def test_improvement_is_measured_from_each_skills_own_start():
    observations = [Observation(PAST, True, 1), Observation(PREPS, True, 1)]

    improved = most_improved_skill(skill_scores(observations, [1], {PAST: 70, PREPS: 30}))

    assert (improved.category, improved.start_score) == (PREPS, 30)


# --- score bands ------------------------------------------------------------------------------


def test_the_bands_cover_every_score_once_and_match_the_status():
    bands = score_bands()

    assert [score for band in bands for score in range(band.lowest, band.highest + 1)] == list(range(101))
    for band in bands:
        assert {skill_status(score, 1) for score in range(band.lowest, band.highest + 1)} == {band.status}


def test_the_api_explains_the_bands(client, headers):  # noqa: F811
    assert client.get(f"{LEARNING}/skills", headers=headers).json()["bands"] == [
        {"status": "weak", "lowest": 0, "highest": 49},
        {"status": "developing", "lowest": 50, "highest": 74},
        {"status": "strong", "lowest": 75, "highest": 100},
    ]


# --- concrete examples in recommendations -----------------------------------------------------


def test_the_example_quotes_the_mistake_and_its_correction():
    example = MistakeExample("I start in Monday.", "I start on Monday.")

    sentence = example_sentence(TargetReason.REPEATED_MISTAKE, example)

    assert sentence == ' Last time you wrote "I start in Monday". Better: "I start on Monday".'
    assert example_sentence(TargetReason.WEAKEST_SKILL, example) == sentence


@pytest.mark.parametrize(
    ("reason", "example"),
    [
        (TargetReason.REPEATED_MISTAKE, None),
        (TargetReason.NOT_PRACTISED, MistakeExample("a", "b")),
        (TargetReason.REVIEW, MistakeExample("a", "b")),
        (TargetReason.WEAKEST_SKILL, MistakeExample("a" * (EXAMPLE_MAX_CHARS + 1), "b")),
    ],
    ids=["no-mistake", "not-practised", "review", "too-long"],
)
def test_no_example_when_it_would_not_help(reason, example):
    assert example_sentence(reason, example) == ""


def test_the_recommendation_shows_the_players_latest_mistake(client, headers, interview):  # noqa: F811
    talk(
        client,
        headers,
        wrong("prepositions", original="at the morning", corrected="in the morning"),
        wrong("prepositions"),
        wrong("prepositions", original="in Monday", corrected="on Monday"),
        wrong("past_simple", original="I goed", corrected="I went"),
    )

    target = client.get(f"{LEARNING}/recommendations", headers=headers).json()["target"]

    assert target["category"] == "prepositions"
    assert target["message"].endswith('Last time you wrote "in Monday". Better: "on Monday".')


def test_the_recommended_quest_shows_the_players_latest_mistake(client, headers, interview, db_session):  # noqa: F811
    talk(client, headers, *[wrong("question_formation")] * 4)
    talk(client, headers, wrong("question_formation", original="Where you live?", corrected="Where do you live?"))
    # Finished without playing it: nothing is recommended while a quest is active
    progress = db_session.scalar(select(QuestProgress).where(QuestProgress.quest_template_id == interview.id))
    progress.status = "completed"
    db_session.commit()

    quests = client.get("/api/quests", headers=headers).json()

    reasons = [quest["recommendation_reason"] for quest in quests if quest["recommended"]]
    assert len(reasons) == 1
    assert 'Last time you wrote "Where you live?". Better: "Where do you live?".' in reasons[0]
