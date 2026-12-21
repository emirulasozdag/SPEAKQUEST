"""NPCs remember the story (#123): the player's decisions reach the AI's story summary, trust has
one level for the prompt and the dashboard, and accepted story actions show a short reaction."""

import pytest
from sqlalchemy import select

from app.content.schema import load_content
from app.content.seed import seed_content
from app.engines.story import STORY_REACTIONS, StoryActionOutcome, StoryProgress, story_reaction
from app.engines.trust import trust_level
from app.models.content import Npc
from app.models.quest_progress import QuestProgress
from app.models.story import NpcRelationship, StoryDecision
from app.services.story import add_trust
from app.models.user import User
from app.services import dialogue as dialogue_service
from app.services.ai.prompts import MAX_STORY_SUMMARY_CHARS
from tests.ai_fakes import reply_json
from tests.test_dialogue_message import EMAIL, headers, interview, seeded, send, use_ai  # noqa: F401
from tests.test_quest_complete import quest_by_slug
from tests.test_quests import complete_in_db


def decide_in_db(db_session, slug: str, decision_id: str, option_id: str) -> None:
    user_id = db_session.scalar(select(User.id).where(User.email == EMAIL))
    quest = quest_by_slug(db_session, slug)
    db_session.add(StoryDecision(user_id=user_id, quest_template_id=quest.id, decision_key=decision_id, choice=option_id))
    db_session.commit()


def summary_for(db_session, npc_slug: str) -> str:
    user_id = db_session.scalar(select(User.id).where(User.email == EMAIL))
    npc = db_session.scalar(select(Npc).where(Npc.slug == npc_slug))
    return dialogue_service._story_summary(db_session, user_id, npc)


# --- decisions in the story summary ----------------------------------------------------------


def test_the_npc_is_told_what_the_player_decided(client, headers, interview, db_session):  # noqa: F811
    decide_in_db(db_session, "meet_your_neighbor", "help_alex_move", "help")
    fake = use_ai(reply_json())

    assert send(client, headers, "I worked in a restaurant.").status_code == 200

    system, _ = fake.calls[0]
    assert "The player helped Alex carry the heavy boxes of plant pots upstairs." in system


def test_a_no_is_remembered_too(client, headers, interview, db_session):  # noqa: F811
    decide_in_db(db_session, "meet_your_neighbor", "help_alex_move", "not_now")

    assert "too tired after the journey to help carry the boxes" in summary_for(db_session, "alex")


def test_the_npcs_own_decisions_come_first(client, headers, interview, db_session):  # noqa: F811
    # Made in this order: Alex's first, then Olivia's
    decide_in_db(db_session, "meet_your_neighbor", "help_alex_move", "help")
    decide_in_db(db_session, "first_day_at_work", "late_customer", "stay_and_help")

    for_olivia = summary_for(db_session, "olivia")
    for_alex = summary_for(db_session, "alex")

    assert for_olivia.index("stayed late at the office") < for_olivia.index("helped Alex carry")
    assert for_alex.index("helped Alex carry") < for_alex.index("stayed late at the office")


def test_a_decision_that_changes_another_npcs_trust_counts_as_theirs(client, headers, interview, db_session):  # noqa: F811
    """Inviting the neighbours is Rosa's decision, but it raises Alex's trust: Alex hears it first."""
    decide_in_db(db_session, "first_day_at_work", "late_customer", "stay_and_help")
    decide_in_db(db_session, "the_river_festival", "invite_neighbours", "invite")

    for_alex = summary_for(db_session, "alex")

    assert for_alex.index("invited them to share the empty table") < for_alex.index("stayed late at the office")


def test_the_longest_story_fits_in_the_prompt(client, headers, interview, db_session):  # noqa: F811
    """Every quest done, the longest option of every decision, every NPC a friend: the longest
    summary there can be. Nothing of it is cut, and it reaches the real system prompt whole."""
    content = load_content()
    user_id = db_session.scalar(select(User.id).where(User.email == EMAIL))
    for quest in content.quests:
        # The interview fixture already finished the first quest; the interview itself is active
        if quest.slug not in {"meet_your_neighbor", "the_job_interview"}:
            complete_in_db(db_session, EMAIL, quest.slug)
        for point in quest.decision_points:
            longest = max(point.options, key=lambda option: len(option.story_note))
            decide_in_db(db_session, quest.slug, point.id, longest.id)
    add_trust(db_session, user_id, {npc.slug: 100 for npc in content.npcs})
    db_session.commit()
    notes = [
        max(point.options, key=lambda option: len(option.story_note)).story_note
        for quest in content.quests
        for point in quest.decision_points
    ]
    done = [quest.title for quest in content.quests if quest.slug != "the_job_interview"]

    for npc in content.npcs:
        summary = summary_for(db_session, npc.slug)
        assert len(summary) <= MAX_STORY_SUMMARY_CHARS, npc.slug
        assert f"{npc.name} trusts the player and sees them as a friend." in summary
        for fact in [*notes, *done]:
            assert fact in summary, (npc.slug, fact)

    # The interview is the last quest left; with it done too the summary is one title longer
    interview_title = next(quest.title for quest in content.quests if quest.slug == "the_job_interview")
    assert max(len(summary_for(db_session, npc.slug)) for npc in content.npcs) + len(", " + interview_title) <= (
        MAX_STORY_SUMMARY_CHARS
    )

    fake = use_ai(reply_json())
    assert send(client, headers, "I worked in a restaurant.").status_code == 200
    system, _ = fake.calls[0]
    assert summary_for(db_session, "olivia") in system


def test_an_older_database_gets_the_notes_when_the_content_is_seeded_again(client, headers, interview, db_session):  # noqa: F811
    """A database seeded before #123 has decisions without story_note. Seeding again (the app does
    it on every start) adds them, and the player's decisions, trust and progress stay."""
    quest = quest_by_slug(db_session, "meet_your_neighbor")
    quest.decision_points = [
        {**point, "options": [{key: value for key, value in option.items() if key != "story_note"} for option in point["options"]]}
        for point in quest.decision_points
    ]
    db_session.commit()
    decide_in_db(db_session, "meet_your_neighbor", "help_alex_move", "help")
    user_id = db_session.scalar(select(User.id).where(User.email == EMAIL))
    add_trust(db_session, user_id, {"alex": 15})
    db_session.commit()

    def saved():
        return (
            db_session.scalars(select(StoryDecision.choice)).all(),
            db_session.execute(select(NpcRelationship.npc_id, NpcRelationship.trust).order_by(NpcRelationship.npc_id)).all(),
            db_session.execute(
                select(QuestProgress.quest_template_id, QuestProgress.status).order_by(QuestProgress.id)
            ).all(),
        )

    before = saved()

    seed_content(db_session)

    db_session.expire_all()
    assert all("story_note" in option for point in quest_by_slug(db_session, "meet_your_neighbor").decision_points for option in point["options"])
    assert saved() == before
    assert before[1]  # the trust row really existed
    assert "helped Alex carry the heavy boxes" in summary_for(db_session, "alex")


def test_every_option_tells_the_npc_what_the_player_did():
    for quest in load_content().quests:
        for point in quest.decision_points:
            for option in point.options:
                assert option.story_note.startswith("The player "), (quest.slug, option.id)
                assert option.story_note.endswith("."), (quest.slug, option.id)


# --- trust level ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("trust", "level"), [(0, "new"), (9, "new"), (10, "acquaintance"), (29, "acquaintance"), (30, "friend"), (100, "friend")]
)
def test_trust_has_three_levels(trust, level):
    assert trust_level(trust) == level


def test_the_dashboard_gets_the_same_level_the_npc_is_told(client, headers, db_session):  # noqa: F811
    npcs = client.get("/api/story/state", headers=headers).json()["npcs"]

    assert [(npc["name"], npc["level"]) for npc in npcs] == [
        ("Alex", "new"), ("Mia", "new"), ("Olivia", "new"), ("Rosa", "new"),
    ]
    assert "Alex has only just met the player." in summary_for(db_session, "alex")


# --- reactions ------------------------------------------------------------------------------


def test_every_story_action_a_quest_allows_has_a_reaction_or_is_continue():
    allowed = {action for quest in load_content().quests for action in quest.allowed_story_actions}

    assert allowed - {"continue"} == set(STORY_REACTIONS)


def test_a_reaction_names_the_npc_and_only_follows_an_accepted_action():
    accepted = StoryActionOutcome(action="npc_pleased", accepted=True, progress=StoryProgress(), trust_change=2)

    assert story_reaction(accepted, "Alex") == "Alex smiles."
    assert story_reaction(StoryActionOutcome("npc_pleased", False, StoryProgress()), "Alex") is None
    assert story_reaction(StoryActionOutcome("continue", True, StoryProgress()), "Alex") is None
