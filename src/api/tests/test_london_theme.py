"""The London theme (#27): the story is set in London, NPCs speak British English and every quest
has short notes on local words that the player sees next to the conversation."""

import copy
import re

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.content.schema import CONTENT_DIR, MAX_CULTURE_NOTES, Content, load_content, read_content_files
from app.content.seed import seed_content
from app.models.content import QuestTemplate
from app.models.player import EnglishLevel
from app.services.ai.prompts import DialogueContext, NpcProfile, QuestBrief, build_prompt
from tests.ai_fakes import job_interview_context
from tests.test_player_profile import login_headers

CONTENT = load_content()
QUESTS = {quest.slug: quest for quest in CONTENT.quests}
FRONTEND = CONTENT_DIR.parents[2] / "frontend"

# American words the content must not use in its own English (the player may still use them)
AMERICAN_WORDS = re.compile(r"\b(apartment|neighbor|color|favorite|sidewalk|pharmacy|subway|vacation|elevator)s?\b", re.I)


def prompt_for(slug: str) -> str:
    quest = QUESTS[slug]
    npc = next(npc for npc in CONTENT.npcs if npc.slug == quest.npc)
    context = DialogueContext(
        npc=NpcProfile.from_content(npc, quest), quest=QuestBrief.from_template(quest), level=EnglishLevel.B1
    )
    return build_prompt(context, "Hi").system


def player_texts() -> list[tuple[str, str]]:
    """Every text of the content files the player can read, with where it comes from."""
    texts = [(f"location {item.slug}", item.description) for item in CONTENT.locations]
    texts += [(f"ending {item.slug}", item.summary) for item in CONTENT.endings]
    for quest in CONTENT.quests:
        texts += [(f"quest {quest.slug}", text) for text in (quest.title, quest.summary, quest.npc_opening)]
        texts += [(f"quest {quest.slug} locked_summary", quest.locked_summary or "")]
        texts += [(f"quest {quest.slug} objective", objective.description) for objective in quest.objectives]
    return texts


# --- content ----------------------------------------------------------------------------------


def test_the_places_are_in_london():
    descriptions = " ".join(location.description for location in CONTENT.locations)

    assert "south-east London" in descriptions
    assert "London Bridge" in descriptions
    assert "Thames" in descriptions


@pytest.mark.parametrize("slug", sorted(QUESTS))
def test_every_quest_has_culture_notes(slug):
    notes = QUESTS[slug].culture_notes

    assert 1 <= len(notes) <= MAX_CULTURE_NOTES
    assert all(note.note.endswith((".", "?", "!", "'")) for note in notes)


def test_no_culture_note_is_repeated_in_another_quest():
    phrases = [note.phrase.lower() for quest in CONTENT.quests for note in quest.culture_notes]

    assert len(phrases) == len(set(phrases))


@pytest.mark.parametrize(("where", "text"), player_texts(), ids=lambda value: value[:40])
def test_the_content_uses_british_english(where, text):
    # The culture notes are the one place where the American word is named on purpose
    assert not AMERICAN_WORDS.search(text), f"{where}: {text}"


def test_prices_are_in_pounds():
    facts = " ".join(QUESTS["the_flat_viewing"].npc_knows + QUESTS["first_day_at_work"].npc_knows)

    assert "£1,350 a month" in facts
    assert "£320 per person" in facts and "£590 per person" in facts


@pytest.mark.parametrize(
    ("break_content", "message"),
    [
        (
            lambda quest: quest["culture_notes"].append({"phrase": "lift", "note": "An elevator."}),
            f"at most {MAX_CULTURE_NOTES} items",
        ),
        (
            lambda quest: quest["culture_notes"].__setitem__(1, {"phrase": "Flat", "note": "Again."}),
            "duplicate culture note",
        ),
        (lambda quest: quest["culture_notes"][0].update(note=""), "at least 1 character"),
        (lambda quest: quest["culture_notes"][0].update(phrase="x" * 41), "at most 40 characters"),
        (lambda quest: quest["culture_notes"][0].update(example="Cheers, mate"), "example"),
    ],
    ids=["too-many-notes", "duplicate-phrase", "empty-note", "long-phrase", "unknown-field"],
)
def test_broken_culture_notes_are_rejected(break_content, message):
    raw = copy.deepcopy(read_content_files())
    break_content(next(quest for quest in raw["quests"] if quest["slug"] == "meet_your_neighbor"))

    with pytest.raises(ValidationError, match=message):
        Content.model_validate(raw)


# --- seed and API -----------------------------------------------------------------------------


def test_the_seed_stores_the_culture_notes(db_session):
    seed_content(db_session)

    row = db_session.scalar(select(QuestTemplate).where(QuestTemplate.slug == "morning_at_the_cafe"))

    assert row.culture_notes == [note.model_dump() for note in QUESTS["morning_at_the_cafe"].culture_notes]
    assert row.culture_notes[0]["phrase"] == "queue"


def test_the_quest_list_and_the_active_quest_show_the_culture_notes(client, db_session):
    seed_content(db_session)
    headers = login_headers(client, "london@example.com")

    quests = {quest["slug"]: quest for quest in client.get("/api/quests", headers=headers).json()}
    assert [note["phrase"] for note in quests["meet_your_neighbor"]["culture_notes"]] == ["flat", "neighbour", "Cheers!"]
    # Language tips are not story secrets, so a locked quest shows them too
    assert quests["the_flat_viewing"]["status"] == "locked"
    assert quests["the_flat_viewing"]["culture_notes"][1]["phrase"] == "council tax"

    started = client.post(f"/api/quests/{quests['meet_your_neighbor']['id']}/start", headers=headers).json()
    assert started["culture_notes"] == quests["meet_your_neighbor"]["culture_notes"]
    assert client.get("/api/quests/active", headers=headers).json()["culture_notes"][0] == {
        "phrase": "flat",
        "note": "British English for an apartment. Alex lives in flat 3B; an American would say apartment 3B.",
    }


# --- AI prompt --------------------------------------------------------------------------------


def test_the_npc_is_told_the_story_is_in_london_and_speaks_british_english():
    system = build_prompt(job_interview_context(), "Hello").system

    assert "a story game set in London" in system
    assert "south-east London" in system and "River Thames" in system
    assert "You speak British English" in system
    assert "Prices are in pounds (£)" in system


def test_the_npc_is_asked_to_use_the_quests_own_phrases():
    system = prompt_for("morning_at_the_cafe")

    assert 'use these British English words in your replies: "queue", "to take away", "builder\'s tea".' in system
    assert '"council tax"' not in system  # a phrase of another quest


def test_a_quest_without_culture_notes_gets_no_phrase_line():
    context = job_interview_context()
    quest = QuestBrief(context.quest.title, context.quest.summary, context.quest.objectives, context.quest.allowed_story_actions)

    system = build_prompt(DialogueContext(npc=context.npc, quest=quest, level=context.level), "Hi").system

    assert "use these British English words" not in system
    assert "You speak British English" in system


def test_american_english_from_the_player_is_never_a_mistake():
    system = build_prompt(job_interview_context(), "I live in an apartment.").system

    assert "American words and spelling (apartment, color, line) are correct English, never a mistake" in system


def test_the_dialogue_service_passes_the_phrases_to_the_prompt(client, db_session):
    from app.services.dialogue import _dialogue_context
    from app.models.quest_progress import QuestProgress
    from app.models.user import User

    seed_content(db_session)
    headers = login_headers(client, "phrases@example.com")
    quests = {quest["slug"]: quest for quest in client.get("/api/quests", headers=headers).json()}
    client.post(f"/api/quests/{quests['meet_your_neighbor']['id']}/start", headers=headers)
    user = db_session.scalar(select(User).where(User.email == "phrases@example.com"))
    progress = db_session.scalar(select(QuestProgress).where(QuestProgress.user_id == user.id))
    template = db_session.get(QuestTemplate, progress.quest_template_id)

    context = _dialogue_context(db_session, user.id, template, progress, EnglishLevel.A2)

    assert context.quest.local_phrases == ("flat", "neighbour", "Cheers!")


# --- frontend ---------------------------------------------------------------------------------


def test_the_dialogue_page_has_the_london_notes_panel():
    html = (FRONTEND / "pages" / "dialogue.html").read_text(encoding="utf-8")
    script = (FRONTEND / "js" / "pages" / "dialogue.js").read_text(encoding="utf-8")

    assert 'id="culture-panel"' in html and 'aria-labelledby="culture-title"' in html
    assert ">London notes</h2>" in html
    assert "showCultureNotes(summary.culture_notes ?? [])" in script
    # The notes are written with textContent, never as HTML
    assert "innerHTML" not in script.split("function showCultureNotes", 1)[1].split("\n}\n", 1)[0]


def test_the_map_and_the_landing_page_say_london():
    map_html = (FRONTEND / "pages" / "map.html").read_text(encoding="utf-8")
    landing = (FRONTEND / "index.html").read_text(encoding="utf-8")
    character = (FRONTEND / "pages" / "character.html").read_text(encoding="utf-8")

    assert ">River Thames</text>" in map_html
    assert "Map of Linden Street in London" in map_html
    assert 'class="sq-map-detail" aria-hidden="true"' in map_html
    assert "You just moved to London." in landing
    assert "Who is moving to London?" in character and ">Move to London</button>" in character
