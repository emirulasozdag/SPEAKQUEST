"""Story Engine (dynamic story).

Tracks chapter, flags and NPC trust, decides which story actions the AI may trigger and checks
quest unlock conditions. Everything in this module is a pure function over StoryProgress (values
in, new values out), so it can be tested without a database; services/story.py loads and stores it.

The AI may suggest a story action; apply_story_action() decides whether it is allowed and what
it changes. Quests and endings both describe what they need as Conditions, and every unlock
decision goes through is_unlocked().
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from app.content.schema import Conditions, Effects, Ending
# Re-exported so callers of the Story Engine find the trust bounds here
from app.engines.trust import TRUST_MAX, TRUST_MIN, clamp_trust  # noqa: F401 (re-exported)

# Story actions that make the quest's NPC like the player a little more. Every other allowed action
# (continue, npc_confused, interview_concern) only colours the conversation and changes nothing:
# a language learner is never punished in the story for being misunderstood.
TRUST_RAISING_ACTIONS = frozenset(
    {
        "npc_pleased",
        "order_taken",
        "viewing_positive",
        "interview_positive",
        "clue_found",
        "directions_understood",
        "customer_helped",
        "stall_ready",
        "visitor_helped",
    }
)
# What the player sees under the NPC's reply when the Story Engine accepts an action (#123): one
# short line about the NPC, filled with the NPC's name. "continue" has none: nothing happened.
STORY_REACTIONS = {
    "npc_pleased": "{npc} smiles.",
    "npc_confused": "{npc} looks a little confused.",
    "order_taken": "{npc} writes down your order.",
    "viewing_positive": "{npc} looks happy with the viewing.",
    "interview_positive": "{npc} nods and makes a note.",
    "interview_concern": "{npc} looks a little unsure and makes a note.",
    "clue_found": "{npc} looks hopeful. That could be a clue!",
    "directions_understood": "{npc} is glad you know the way now.",
    "customer_helped": "{npc} is pleased you helped the customer.",
    "stall_ready": "{npc} is happy: the stall is ready.",
    "visitor_helped": "{npc} smiles. You helped a visitor.",
}
# The most trust one AI-suggested action can add. Decisions (+15) and quest rewards (+5/+10) are
# what move the story; a pleased NPC is only a small bonus on top.
ACTION_TRUST_STEP = 2
# The most trust story actions can add during one quest, however long the player keeps talking.
# Decisions and quest rewards are not limited by this; they are what the story is built on.
ACTION_TRUST_CAP_PER_QUEST = 6


@dataclass(frozen=True)
class StoryProgress:
    """What is known about one player when deciding what is unlocked for them."""

    completed_quests: frozenset[str] = frozenset()
    # Flags are set by decisions the player made (#17)
    flags: frozenset[str] = frozenset()
    # NPC trust 0-100 by NPC slug; a missing NPC counts as 0
    trust: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class QuestRules:
    """The parts of a quest template the Story Engine needs."""

    npc: str
    allowed_story_actions: frozenset[str]


@dataclass(frozen=True)
class StoryActionOutcome:
    action: str
    # False when the quest template does not allow this action; nothing changes then
    accepted: bool
    progress: StoryProgress
    # Trust actually added to the quest's NPC, after clamping (0 when nothing changed)
    trust_change: int = 0


def is_unlocked(conditions: Conditions, progress: StoryProgress) -> bool:
    """True when every listed condition holds. No conditions means always unlocked."""
    return (
        all(slug in progress.completed_quests for slug in conditions.quests_completed)
        and all(flag in progress.flags for flag in conditions.flags)
        and all(progress.trust.get(npc, 0) >= minimum for npc, minimum in conditions.min_trust.items())
    )


def unmet_conditions(conditions: Conditions, progress: StoryProgress) -> Conditions:
    """The part of the conditions that does not hold yet; empty exactly when is_unlocked() is True.
    Used to tell the player why a quest is still locked."""
    return Conditions(
        quests_completed=[slug for slug in conditions.quests_completed if slug not in progress.completed_quests],
        flags=[flag for flag in conditions.flags if flag not in progress.flags],
        min_trust={
            npc: minimum for npc, minimum in conditions.min_trust.items() if progress.trust.get(npc, 0) < minimum
        },
    )


def apply_story_action(
    progress: StoryProgress, quest: QuestRules, action: str, gained_in_quest: int = 0
) -> StoryActionOutcome:
    """Apply an AI-suggested story action if the quest allows it.

    An action that is not in the quest's allowed_story_actions is refused and changes nothing,
    whatever the AI claims. An allowed action changes at most the quest NPC's trust, by at most
    ACTION_TRUST_STEP, never beyond TRUST_MAX, and never beyond ACTION_TRUST_CAP_PER_QUEST in total
    for the quest (gained_in_quest is what earlier actions in the same quest already added).
    """
    if action not in quest.allowed_story_actions:
        return StoryActionOutcome(action=action, accepted=False, progress=progress)
    step = min(ACTION_TRUST_STEP, ACTION_TRUST_CAP_PER_QUEST - gained_in_quest)
    if action not in TRUST_RAISING_ACTIONS or step <= 0:
        return StoryActionOutcome(action=action, accepted=True, progress=progress)

    updated = apply_trust_changes(progress, {quest.npc: step})
    change = updated.trust.get(quest.npc, 0) - progress.trust.get(quest.npc, 0)
    return StoryActionOutcome(action=action, accepted=True, progress=updated, trust_change=change)


def story_reaction(outcome: StoryActionOutcome, npc_name: str) -> str | None:
    """The line shown under the NPC's reply, or None for a refused action or plain "continue"."""
    if not outcome.accepted:
        return None
    template = STORY_REACTIONS.get(outcome.action)
    return template.format(npc=npc_name) if template else None


def apply_trust_changes(progress: StoryProgress, changes: Mapping[str, int]) -> StoryProgress:
    """Add trust changes (from quest rewards or decisions), keeping every value within 0-100."""
    if not changes:
        return progress
    trust = dict(progress.trust)
    for npc, change in changes.items():
        trust[npc] = clamp_trust(trust.get(npc, 0) + change)
    return replace(progress, trust=trust)


def apply_decision(progress: StoryProgress, effects: Effects) -> StoryProgress:
    """The story after a decision: its flags are added and its trust changes applied (0-100).

    Which decisions are valid, and that each is made only once, is checked before this is called;
    here a decision only ever adds flags, it never removes one.
    """
    updated = apply_trust_changes(progress, effects.trust)
    return replace(updated, flags=updated.flags | frozenset(effects.flags))


def choose_ending(endings: Sequence[Ending], progress: StoryProgress) -> Ending:
    """The one place that decides a player's ending: the first ending whose conditions hold.

    Endings are checked in content order (endings.json); the last one has no conditions, so every
    player reaches an ending (the content schema guarantees this).
    """
    for ending in endings:
        if is_unlocked(ending.conditions, progress):
            return ending
    raise ValueError("no ending matches; the last ending in endings.json must have no conditions")


def current_chapter(open_quest_chapters: Iterable[int], completed_quest_chapters: Iterable[int]) -> int:
    """The chapter the player is in: the earliest chapter that still has a quest to play.

    Open quests are the available and active ones. When none are left, the player stays in the
    last chapter they finished; a new player is in chapter 1.
    """
    open_chapters = list(open_quest_chapters)
    if open_chapters:
        return min(open_chapters)
    return max(completed_quest_chapters, default=1)
