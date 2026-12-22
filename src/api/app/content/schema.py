"""Story content: locations, NPCs, quest templates and endings.

The content lives in JSON files next to this module (see docs/story-bible.md for the format).
load_content() reads and checks all of them, so the seed command and the tests share one
definition of valid content. Content files are written by the team, never by the AI.
"""

import json
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

from app.engines.badges import CriterionType
from app.engines.categories import SkillCategory
from app.engines.trust import TRUST_MAX
from app.models.player import EnglishLevel

CONTENT_DIR = Path(__file__).resolve().parent

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Trust = Annotated[int, Field(ge=0, le=100)]
TrustChange = Annotated[int, Field(ge=-100, le=100)]


class _ContentModel(BaseModel):
    # A misspelled field name in a content file is an error, not something to ignore
    model_config = ConfigDict(extra="forbid", frozen=True)


class Location(_ContentModel):
    slug: Slug
    name: Text
    description: Text
    sort_order: int


class Npc(_ContentModel):
    slug: Slug
    location: Slug
    name: Text
    role: Text
    personality: Text
    speaking_style: Text
    knows: list[Text] = []


class Conditions(_ContentModel):
    """Used for quest prerequisites and ending conditions; every listed condition must hold."""

    quests_completed: list[Slug] = []
    flags: list[Slug] = []
    min_trust: dict[Slug, Trust] = {}

    def is_empty(self) -> bool:
        return not (self.quests_completed or self.flags or self.min_trust)


class Effects(_ContentModel):
    flags: list[Slug] = []
    trust: dict[Slug, TrustChange] = {}


class Rewards(_ContentModel):
    xp: int = Field(ge=0)
    trust: dict[Slug, TrustChange] = {}


class Objective(_ContentModel):
    id: Slug
    description: Text


class CultureNote(_ContentModel):
    """A short note about London life or British English that the player sees during the quest."""

    phrase: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


MAX_CULTURE_NOTES = 3


class DecisionOption(_ContentModel):
    id: Slug
    label: Text
    # What the player did, as one short past-tense sentence about "the player". NPCs are told it
    # in the story summary (#123), so it must make sense to every NPC, not only the quest's own.
    story_note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    effects: Effects = Effects()
    # What the player sees once they chose this: the NPC's answer to it
    reaction: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)] | None = None


class DecisionPoint(_ContentModel):
    id: Slug
    prompt: Text
    options: list[DecisionOption] = Field(min_length=2)

    @model_validator(mode="after")
    def option_ids_are_unique(self) -> "DecisionPoint":
        _require_unique([option.id for option in self.options], f"option in decision {self.id!r}")
        return self


class QuestTemplate(_ContentModel):
    slug: Slug
    title: Text
    chapter: int = Field(ge=1)
    location: Slug
    npc: Slug
    target_skills: list[SkillCategory] = Field(min_length=1)
    min_level: EnglishLevel
    max_level: EnglishLevel
    summary: Text
    npc_opening: Text
    objectives: list[Objective] = Field(min_length=1)
    prerequisites: Conditions = Conditions()
    rewards: Rewards
    allowed_story_actions: list[Slug] = Field(min_length=1)
    decision_points: list[DecisionPoint] = []
    # Shown instead of summary while the quest is locked. summary may describe decisions that open
    # the quest; this text must not, because the player may not have made them (or never will).
    locked_summary: Text | None = None
    # What the quest's NPC knows only during this quest, on top of the NPC's own knows: story events
    # that have not happened before it, so the NPC cannot talk about them in earlier quests.
    npc_knows: list[Text] = []
    # Short notes on London life and British English (#27). The player sees them next to the
    # conversation and the NPC is asked to use the phrases when they fit the scene.
    culture_notes: list[CultureNote] = Field(default=[], max_length=MAX_CULTURE_NOTES)

    @model_validator(mode="after")
    def check_quest(self) -> "QuestTemplate":
        levels = list(EnglishLevel)
        if levels.index(self.min_level) > levels.index(self.max_level):
            raise ValueError(f"quest {self.slug!r}: min_level is above max_level")
        _require_unique([objective.id for objective in self.objectives], f"objective in quest {self.slug!r}")
        _require_unique([point.id for point in self.decision_points], f"decision in quest {self.slug!r}")
        _require_unique([note.phrase.lower() for note in self.culture_notes], f"culture note in quest {self.slug!r}")
        if self.locked_summary is None and not self.prerequisites.is_empty():
            raise ValueError(f"quest {self.slug!r}: a quest with prerequisites needs a locked_summary")
        return self


class Chapter(_ContentModel):
    """A chapter of the story (#122): the quests share its number, the player sees its title."""

    number: int = Field(ge=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Ending(_ContentModel):
    slug: Slug
    title: Text
    summary: Text
    conditions: Conditions = Conditions()


class Content(_ContentModel):
    """All content together, so references between files can be checked."""

    locations: list[Location]
    npcs: list[Npc]
    quests: list[QuestTemplate]
    chapters: list[Chapter] = Field(min_length=1)
    # Checked in order; the first ending whose conditions hold is the one the player reaches
    endings: list[Ending] = Field(min_length=2)

    @model_validator(mode="after")
    def check_references(self) -> "Content":
        location_slugs = _require_unique([location.slug for location in self.locations], "location")
        npc_slugs = _require_unique([npc.slug for npc in self.npcs], "NPC")
        quest_slugs = _require_unique([quest.slug for quest in self.quests], "quest")
        _require_unique([ending.slug for ending in self.endings], "ending")
        self._check_chapters()
        npc_location = {npc.slug: npc.location for npc in self.npcs}

        for npc in self.npcs:
            _require_known(npc.location, location_slugs, f"NPC {npc.slug!r} location")

        for quest in self.quests:
            where = f"quest {quest.slug!r}"
            _require_known(quest.location, location_slugs, f"{where} location")
            _require_known(quest.npc, npc_slugs, f"{where} NPC")
            if npc_location[quest.npc] != quest.location:
                raise ValueError(f"{where}: NPC {quest.npc!r} does not live at {quest.location!r}")
            self._check_conditions(quest.prerequisites, quest_slugs, npc_slugs, f"{where} prerequisites")
            for npc in quest.rewards.trust:
                _require_known(npc, npc_slugs, f"{where} reward trust")
            for point in quest.decision_points:
                for option in point.options:
                    for npc in option.effects.trust:
                        _require_known(npc, npc_slugs, f"{where} decision {point.id!r} trust")

        for ending in self.endings:
            self._check_conditions(ending.conditions, quest_slugs, npc_slugs, f"ending {ending.slug!r}")

        self._check_start_quest()
        self._check_no_prerequisite_cycles()
        self._check_flags()
        self._check_trust_is_reachable()
        self._check_endings()
        return self

    def _check_conditions(self, conditions: Conditions, quests: set, npcs: set, where: str) -> None:
        for quest in conditions.quests_completed:
            _require_known(quest, quests, f"{where} quest")
        for npc in conditions.min_trust:
            _require_known(npc, npcs, f"{where} trust")

    def _check_chapters(self) -> None:
        """Chapters are numbered 1, 2, 3... without gaps, and every quest is in one of them."""
        numbers = [chapter.number for chapter in self.chapters]
        if sorted(numbers) != list(range(1, len(numbers) + 1)):
            raise ValueError(f"chapters must be numbered 1 to {len(numbers)} once each, got {sorted(numbers)}")
        for quest in self.quests:
            if quest.chapter not in numbers:
                raise ValueError(f"quest {quest.slug!r} is in chapter {quest.chapter}, which has no title")

    def _check_start_quest(self) -> None:
        starts = [quest.slug for quest in self.quests if quest.prerequisites.is_empty()]
        if len(starts) != 1:
            raise ValueError(f"exactly one quest must have no prerequisites, found {starts}")

    def _check_no_prerequisite_cycles(self) -> None:
        needs = {quest.slug: quest.prerequisites.quests_completed for quest in self.quests}
        finished: set[str] = set()

        def visit(slug: str, path: list[str]) -> None:
            if slug in path:
                raise ValueError(f"quest prerequisites form a cycle: {' -> '.join([*path, slug])}")
            if slug in finished:
                return
            for required in needs[slug]:
                visit(required, [*path, slug])
            finished.add(slug)

        for slug in needs:
            visit(slug, [])

    def _check_flags(self) -> None:
        """Every flag a condition needs must be set by some decision, and every flag a decision
        sets must matter somewhere; otherwise content is either unreachable or dead."""
        set_by_decisions = {
            flag
            for quest in self.quests
            for point in quest.decision_points
            for option in point.options
            for flag in option.effects.flags
        }
        conditions = [quest.prerequisites for quest in self.quests] + [e.conditions for e in self.endings]
        required = {flag for condition in conditions for flag in condition.flags}
        if missing := sorted(required - set_by_decisions):
            raise ValueError(f"flags no decision ever sets: {missing}")
        if unused := sorted(set_by_decisions - required):
            raise ValueError(f"flags set by decisions but never used: {unused}")

    def _check_trust_is_reachable(self) -> None:
        """A trust threshold is reachable only if the possible trust gains add up to it."""
        best_trust: dict[str, int] = {}
        for quest in self.quests:
            for npc, change in quest.rewards.trust.items():
                best_trust[npc] = best_trust.get(npc, 0) + max(change, 0)
            for point in quest.decision_points:
                for npc in {npc for option in point.options for npc in option.effects.trust}:
                    gain = max(option.effects.trust.get(npc, 0) for option in point.options)
                    best_trust[npc] = best_trust.get(npc, 0) + max(gain, 0)

        conditions = [(f"quest {q.slug!r}", q.prerequisites) for q in self.quests]
        conditions += [(f"ending {e.slug!r}", e.conditions) for e in self.endings]
        for where, condition in conditions:
            for npc, needed in condition.min_trust.items():
                if best_trust.get(npc, 0) < needed:
                    raise ValueError(f"{where} needs trust {needed} with {npc!r}, which can never be reached")

    def _check_endings(self) -> None:
        *specific, fallback = self.endings
        if not fallback.conditions.is_empty():
            raise ValueError("the last ending must have no conditions, so every player reaches an ending")
        if any(ending.conditions.is_empty() for ending in specific):
            raise ValueError("only the last ending may have no conditions")


def _require_unique(values: list[str], kind: str) -> set[str]:
    duplicates = sorted({value for value in values if values.count(value) > 1})
    if duplicates:
        raise ValueError(f"duplicate {kind} ids: {duplicates}")
    return set(values)


def _require_known(value: str, known: set[str], where: str) -> None:
    if value not in known:
        raise ValueError(f"{where} refers to unknown {value!r}")


def read_content_files(content_dir: Path = CONTENT_DIR) -> dict:
    """Read the raw JSON content; quests come from one file each in quests/."""

    def read(path: Path):
        return json.loads(path.read_text(encoding="utf-8"))

    return {
        "locations": read(content_dir / "locations.json"),
        "npcs": read(content_dir / "npcs.json"),
        "quests": [read(path) for path in sorted((content_dir / "quests").glob("*.json"))],
        "endings": read(content_dir / "endings.json"),
        "chapters": read(content_dir / "chapters.json"),
    }


def load_content(content_dir: Path = CONTENT_DIR) -> Content:
    """Read and validate all content. Raises pydantic.ValidationError when something is wrong."""
    return Content.model_validate(read_content_files(content_dir))



@cache
def _chapter_titles() -> dict[int, str]:
    return {chapter.number: chapter.title for chapter in load_content().chapters}


def chapter_title(number: int) -> str | None:
    """The title of a chapter, e.g. 2 -> "Settling In" (chapters.json, #122). None for a number the
    content does not know, such as a quest a test made up."""
    return _chapter_titles().get(number)

# --- level test (#95) ---------------------------------------------------------------------------

Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class PlacementQuestion(_ContentModel):
    id: Slug
    skill: SkillCategory
    level: EnglishLevel
    prompt: Text
    options: list[Option] = Field(min_length=3, max_length=4)
    # Index of the right option; it never leaves the server
    answer: int = Field(ge=0)

    @model_validator(mode="after")
    def check_question(self) -> "PlacementQuestion":
        if self.answer >= len(self.options):
            raise ValueError(f"question {self.id!r}: answer {self.answer} is not one of its options")
        _require_unique([option.casefold() for option in self.options], f"option in question {self.id!r}")
        return self


class WritingTask(_ContentModel):
    prompt: Text
    min_words: int = Field(ge=1)
    max_chars: int = Field(ge=100, le=1000)


class PlacementTest(_ContentModel):
    writing_task: WritingTask
    questions: list[PlacementQuestion] = Field(min_length=1)

    @model_validator(mode="after")
    def check_test(self) -> "PlacementTest":
        _require_unique([question.id for question in self.questions], "placement question")
        # Every skill is tested at A2 and B1; A1 and B2 add a few questions at the ends (#113), so the
        # test stays short while it can still tell a beginner from A2 and B2 from B1.
        for skill in SkillCategory:
            levels = {question.level for question in self.questions if question.skill == skill}
            if not {EnglishLevel.A2, EnglishLevel.B1} <= levels:
                raise ValueError(f"skill {skill.value!r} needs one A2 and one B1 question at least")
        for level in (EnglishLevel.A1, EnglishLevel.B2):
            if not any(question.level == level for question in self.questions):
                raise ValueError(f"the test needs at least one {level.value} question")
        return self


def load_placement(content_dir: Path = CONTENT_DIR) -> PlacementTest:
    """Read and validate placement.json. Raises pydantic.ValidationError when it is wrong."""
    return PlacementTest.model_validate(json.loads((content_dir / "placement.json").read_text(encoding="utf-8")))

# --- badges (#93) -------------------------------------------------------------------------------

BadgeSlug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=40)]


class BadgeCriterion(_ContentModel):
    type: CriterionType
    threshold: int = Field(ge=1)


class Badge(_ContentModel):
    """One badge of badges.json. The criterion is checked by the backend (engines/badges.py)."""

    slug: BadgeSlug
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    description: Text
    # A single emoji shown next to the title; decorative, so the page hides it from screen readers
    icon: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8)]
    criterion: BadgeCriterion

    @model_validator(mode="after")
    def check_badge(self) -> "Badge":
        if self.criterion.type == CriterionType.ENDING_REACHED and self.criterion.threshold != 1:
            raise ValueError(f"badge {self.slug!r}: an ending_reached badge needs threshold 1")
        if self.criterion.type == CriterionType.NPC_TRUST and self.criterion.threshold > TRUST_MAX:
            raise ValueError(f"badge {self.slug!r}: trust never goes above {TRUST_MAX}")
        return self


_BADGE_LIST = TypeAdapter(list[Badge])


def load_badges(content_dir: Path = CONTENT_DIR) -> tuple[Badge, ...]:
    """Read and validate badges.json. Raises pydantic.ValidationError or ValueError when it is wrong."""
    badges = _BADGE_LIST.validate_python(json.loads((content_dir / "badges.json").read_text(encoding="utf-8")))
    _require_unique([badge.slug for badge in badges], "badge")
    return tuple(badges)


# --- rule cards (#121) --------------------------------------------------------------------------

RuleText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
RuleExampleText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
RULE_EXAMPLES = 2


class RuleExample(_ContentModel):
    wrong: RuleExampleText
    right: RuleExampleText

    @model_validator(mode="after")
    def check_example(self) -> "RuleExample":
        if self.wrong.casefold() == self.right.casefold():
            raise ValueError(f"rule example {self.right!r}: the wrong and the right sentence are the same")
        return self


class RuleCard(_ContentModel):
    """The short rule of one skill (rules.json), opened from a correction and from "Practise next"."""

    category: SkillCategory
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    # In English, like the rest of the interface, and in Turkish, like the corrections' explanations
    rule: RuleText
    rule_tr: RuleText
    examples: list[RuleExample] = Field(min_length=RULE_EXAMPLES, max_length=RULE_EXAMPLES)


_RULE_LIST = TypeAdapter(list[RuleCard])


def load_rules(content_dir: Path = CONTENT_DIR) -> tuple[RuleCard, ...]:
    """Read and validate rules.json: one card per skill, in the order of SkillCategory."""
    rules = _RULE_LIST.validate_python(json.loads((content_dir / "rules.json").read_text(encoding="utf-8")))
    _require_unique([rule.category for rule in rules], "rule card")
    missing = set(SkillCategory) - {rule.category for rule in rules}
    if missing:
        raise ValueError(f"rules.json has no card for {sorted(missing)}")
    order = list(SkillCategory)
    return tuple(sorted(rules, key=lambda rule: order.index(rule.category)))
