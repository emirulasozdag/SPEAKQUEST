"""What a quest means for one player: locked, available, active or completed; starting and
completing one.

Two things are stored per player, nothing else: a quest_progress row exists once a quest was
started (status active or completed). Whether an untouched quest is locked or available is
computed on every request by the Story Engine's is_unlocked(), so it can never go stale.
Starting and completing a quest also move the player's story state (location, trust, chapter).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from enum import StrEnum
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.content.schema import Badge, Conditions, Ending
from app.core.days import UTC
from app.engines.categories import SkillCategory
from app.engines.progression import XpGain, add_xp
from app.engines.quest import PlayerSnapshot, QuestCandidate, QuestRecommendation, choose_next_quest
from app.engines.story import StoryProgress, current_chapter, is_unlocked, unmet_conditions
from app.models.content import Npc, QuestTemplate
from app.models.dialogue import DialogueMessage, MessageRole
from app.models.free_chat import FreeChat, FreeChatStatus
from app.models.quest_progress import QuestProgress, QuestProgressStatus
from app.models.player import EnglishLevel, LearningGoal
from app.models.story import StoryDecision
from app.services.badges import award_after
from app.services.learning import get_skill_scores, load_last_mistakes
from app.services.locks import lock_player
from app.services.players import get_profile
from app.services.story import add_trust, ending_for, get_story_state, load_story_progress, open_decision_ids


class QuestStatus(StrEnum):
    LOCKED = "locked"
    AVAILABLE = "available"
    ACTIVE = "active"
    COMPLETED = "completed"


class QuestNotFoundError(Exception):
    pass


class QuestStartRefusedError(Exception):
    """The quest exists but cannot be started now. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal["locked", "already_active", "already_completed", "another_active"],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class QuestCompleteRefusedError(Exception):
    """The quest exists but cannot be completed now. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal["not_started", "already_completed", "objectives_not_met", "decision_open", "no_character"],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class PlayerQuest:
    quest: QuestTemplate
    status: QuestStatus
    progress: QuestProgress | None


def visible_summary(quest: QuestTemplate, status: QuestStatus) -> str:
    """The summary the player may see. A locked quest shows its neutral locked_summary: summary may
    describe a decision the player has not made, and it is not sent at all until the quest opens."""
    if status == QuestStatus.LOCKED and quest.locked_summary:
        return quest.locked_summary
    return quest.summary


def quest_statuses(db: Session, user_id: int, quests: Iterable[QuestTemplate]) -> dict[str, QuestStatus]:
    """The status of each quest for this player, keyed by quest slug."""
    quests = list(quests)
    progress_by_quest = _progress_by_quest(db, user_id)
    story = load_story_progress(db, user_id)
    return {quest.slug: _status_of(quest, progress_by_quest.get(quest.id), story) for quest in quests}


def list_player_quests(db: Session, user_id: int) -> list[PlayerQuest]:
    quests = db.scalars(
        select(QuestTemplate)
        .options(selectinload(QuestTemplate.location), selectinload(QuestTemplate.npc))
        .order_by(QuestTemplate.chapter, QuestTemplate.id)
    ).all()
    progress_by_quest = _progress_by_quest(db, user_id)
    story = load_story_progress(db, user_id)
    return [
        PlayerQuest(quest, _status_of(quest, progress_by_quest.get(quest.id), story), progress_by_quest.get(quest.id))
        for quest in quests
    ]


def lock_reasons(db: Session, user_id: int, items: Iterable[PlayerQuest]) -> dict[str, str]:
    """Why each locked quest is still locked, for the player, keyed by quest slug.

    Built from the Story Engine's unmet_conditions(), so it always matches what is_unlocked()
    decides. A flag only says which quest's choice opens the quest, never which option, so the
    story keeps its surprises. When that choice was already made the other way, the quest stays
    closed for good and the reason says so.
    """
    items = list(items)
    locked = [item for item in items if item.status == QuestStatus.LOCKED]
    if not locked:
        return {}
    titles = {item.quest.slug: item.quest.title for item in items}
    # The quest and decision point whose option sets each flag
    flag_sources = {
        flag: (item.quest, point["id"])
        for item in items
        for point in item.quest.decision_points
        for option in point["options"]
        for flag in option.get("effects", {}).get("flags", [])
    }
    decided = set(
        db.execute(
            select(StoryDecision.quest_template_id, StoryDecision.decision_key).where(StoryDecision.user_id == user_id)
        ).tuples()
    )
    npc_names = dict(db.execute(select(Npc.slug, Npc.name)).tuples().all())
    story = load_story_progress(db, user_id)

    reasons = {}
    for item in locked:
        missing = unmet_conditions(Conditions.model_validate(item.quest.prerequisites), story)
        sources = [flag_sources[flag] for flag in missing.flags if flag in flag_sources]
        closed = [quest for quest, point in sources if (quest.id, point) in decided]
        if closed:
            reasons[item.quest.slug] = (
                f"Your choice in {closed[0].title} took the story another way, so this quest stays closed."
            )
            continue
        parts = []
        if missing.quests_completed:
            parts.append(f"Complete {_join([titles[slug] for slug in missing.quests_completed])} first.")
        open_choices = list(dict.fromkeys(quest.title for quest, _ in sources))
        if open_choices:
            parts.append(f"Opens through a choice you make in {_join(open_choices)}.")
        for npc, minimum in missing.min_trust.items():
            parts.append(f"{npc_names.get(npc, npc)} needs to trust you more ({story.trust.get(npc, 0)} of {minimum}).")
        reasons[item.quest.slug] = " ".join(parts)
    return reasons


def get_active_quest(db: Session, user_id: int) -> PlayerQuest | None:
    progress = db.scalar(
        select(QuestProgress)
        .where(QuestProgress.user_id == user_id, QuestProgress.status == QuestProgressStatus.ACTIVE)
        .options(
            selectinload(QuestProgress.quest).selectinload(QuestTemplate.location),
            selectinload(QuestProgress.quest).selectinload(QuestTemplate.npc),
        )
    )
    return None if progress is None else PlayerQuest(progress.quest, QuestStatus.ACTIVE, progress)


def finish_open_chats(db: Session, user_id: int) -> None:
    """End the player's open free chat, if any (#139): a quest and a chat never run together.
    Does not commit."""
    db.execute(
        update(FreeChat)
        .where(FreeChat.user_id == user_id, FreeChat.status == FreeChatStatus.ACTIVE)
        .values(status=FreeChatStatus.FINISHED, finished_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )


def start_quest(db: Session, user_id: int, quest_id: int) -> PlayerQuest:
    """Start a quest for this player or raise why it cannot be started."""
    quest = _load_quest(db, quest_id)
    # A chat opening, or a reset, at the same moment waits until this quest is stored (#139)
    lock_player(db, user_id)

    existing = db.scalar(
        select(QuestProgress).where(QuestProgress.user_id == user_id, QuestProgress.quest_template_id == quest.id)
    )
    if existing is not None:
        raise _already_started(existing)
    if not is_unlocked(Conditions.model_validate(quest.prerequisites), load_story_progress(db, user_id)):
        raise QuestStartRefusedError("locked", "This quest is still locked. Finish the earlier quests first.")
    if get_active_quest(db, user_id) is not None:
        raise QuestStartRefusedError("another_active", "Finish your active quest before starting another one.")

    progress = QuestProgress(user_id=user_id, quest_template_id=quest.id, status=QuestProgressStatus.ACTIVE)
    db.add(progress)
    try:
        db.flush()
        # Every conversation opens with the NPC's line from the template, saved with the quest
        db.add(DialogueMessage(quest_progress_id=progress.id, role=MessageRole.NPC, text=quest.npc_opening))
        if (story := get_story_state(db, user_id)) is not None:
            story.current_location_id = quest.location_id
        finish_open_chats(db, user_id)
        # Read back before the commit lets a waiting reset go ahead and delete the row
        db.refresh(progress)
        db.commit()
    except IntegrityError:
        # Two requests raced past the checks above; the database constraints decide who won
        db.rollback()
        existing = db.scalar(
            select(QuestProgress).where(QuestProgress.user_id == user_id, QuestProgress.quest_template_id == quest.id)
        )
        if existing is not None:
            raise _already_started(existing) from None
        raise QuestStartRefusedError(
            "another_active", "Finish your active quest before starting another one."
        ) from None
    return PlayerQuest(quest, QuestStatus.ACTIVE, progress)


@dataclass(frozen=True)
class CompletedQuest:
    item: PlayerQuest
    gain: XpGain
    # Set when this was the last quest the player could play: the story has ended
    ending: Ending | None = None
    # Quests that finishing this one (with the decisions made in it) has just unlocked
    unlocked: tuple[QuestTemplate, ...] = ()
    # Badges finishing this quest earned (#93)
    badges: tuple[Badge, ...] = ()


def complete_quest(db: Session, user_id: int, quest_id: int, zone: tzinfo = UTC) -> CompletedQuest:
    """Complete the player's active quest and pay its XP once, or raise why it cannot be completed.

    Only the quest's objectives decide: every objective id must be in objectives_met, which the
    backend fills while checking the conversation. Grammar mistakes never block completion, and
    nothing the client sends is trusted.
    """
    quest = _load_quest(db, quest_id)
    # Before the progress is read: a reset at the same moment is then either finished or still waiting
    lock_player(db, user_id)
    progress = db.scalar(
        select(QuestProgress).where(QuestProgress.user_id == user_id, QuestProgress.quest_template_id == quest.id)
    )
    if progress is None:
        raise QuestCompleteRefusedError("not_started", "Start this quest before completing it.")
    if progress.status == QuestProgressStatus.COMPLETED:
        raise _already_completed()
    met = set(progress.objectives_met)
    if any(objective["id"] not in met for objective in quest.objectives):
        raise QuestCompleteRefusedError(
            "objectives_not_met", "You have not reached every objective of this quest yet."
        )
    if open_decision_ids(db, user_id, quest):
        # The story only branches through decisions, so a quest cannot end with one left open
        raise QuestCompleteRefusedError("decision_open", "Make your choice before finishing this quest.")
    profile = get_profile(db, user_id)
    if profile is None:
        raise QuestCompleteRefusedError("no_character", "Create your character before completing a quest.")

    locked_before = {item.quest.id for item in list_player_quests(db, user_id) if item.status == QuestStatus.LOCKED}
    reward = quest.rewards["xp"]
    # Only the request that flips the row from active to completed pays; a second request for the
    # same quest waits on this row lock and then finds nothing left to update
    flipped = db.execute(
        update(QuestProgress)
        .where(QuestProgress.id == progress.id, QuestProgress.status == QuestProgressStatus.ACTIVE)
        .values(status=QuestProgressStatus.COMPLETED, completed_at=datetime.now(timezone.utc), xp_awarded=reward)
    ).rowcount
    if flipped != 1:
        db.rollback()
        raise _already_completed()

    # One active quest per player, so no other completion can change this profile meanwhile
    gain = add_xp(profile.xp, reward)
    profile.xp = gain.xp
    profile.level = gain.level
    add_trust(db, user_id, quest.rewards.get("trust", {}))
    _update_chapter(db, user_id)
    ending = _close_story_if_finished(db, user_id)
    unlocked = tuple(
        item.quest
        for item in list_player_quests(db, user_id)
        if item.quest.id in locked_before and item.status != QuestStatus.LOCKED
    )
    # Read back before the commit lets a waiting reset go ahead and delete the row
    db.refresh(progress)
    db.commit()
    badges = award_after(db, user_id, zone)
    return CompletedQuest(PlayerQuest(quest, QuestStatus.COMPLETED, progress), gain, ending, unlocked, badges)


def recommend_quest(db: Session, user_id: int) -> QuestRecommendation | None:
    """The Adaptive Quest Engine's choice for this player; None without a character, while a
    quest is active, or when nothing can be started."""
    profile = get_profile(db, user_id)
    if profile is None or get_active_quest(db, user_id) is not None:
        return None
    quests = list_player_quests(db, user_id)
    player = PlayerSnapshot(
        level=EnglishLevel(profile.english_level),
        goal=LearningGoal(profile.learning_goal),
        skills=get_skill_scores(db, user_id),
        story=load_story_progress(db, user_id),
        started=frozenset(item.quest.slug for item in quests if item.progress is not None),
        last_mistakes=load_last_mistakes(db, user_id),
    )
    return choose_next_quest(player, [_candidate(item.quest) for item in quests])


def _candidate(quest: QuestTemplate) -> QuestCandidate:
    return QuestCandidate(
        slug=quest.slug,
        title=quest.title,
        npc=quest.npc.slug,
        npc_name=quest.npc.name,
        chapter=quest.chapter,
        target_skills=tuple(SkillCategory(skill) for skill in quest.target_skills),
        min_level=EnglishLevel(quest.min_level),
        max_level=EnglishLevel(quest.max_level),
        prerequisites=Conditions.model_validate(quest.prerequisites),
    )


def _close_story_if_finished(db: Session, user_id: int) -> Ending | None:
    """When no quest is left to play, the Story Engine picks the ending and the story closes."""
    story = get_story_state(db, user_id)
    if story is None or story.ending is not None:
        return None
    statuses = {item.status for item in list_player_quests(db, user_id)}
    if statuses & {QuestStatus.AVAILABLE, QuestStatus.ACTIVE}:
        return None
    ending = ending_for(db, user_id)
    story.ending = ending.slug
    return ending


def _update_chapter(db: Session, user_id: int) -> None:
    story = get_story_state(db, user_id)
    if story is None:
        return
    quests = list_player_quests(db, user_id)
    story.chapter = current_chapter(
        open_quest_chapters=[q.quest.chapter for q in quests if q.status in (QuestStatus.AVAILABLE, QuestStatus.ACTIVE)],
        completed_quest_chapters=[q.quest.chapter for q in quests if q.status == QuestStatus.COMPLETED],
    )


def _load_quest(db: Session, quest_id: int) -> QuestTemplate:
    quest = db.scalar(
        select(QuestTemplate)
        .where(QuestTemplate.id == quest_id)
        .options(selectinload(QuestTemplate.location), selectinload(QuestTemplate.npc))
    )
    if quest is None:
        raise QuestNotFoundError
    return quest


def _already_completed() -> QuestCompleteRefusedError:
    return QuestCompleteRefusedError("already_completed", "You have already completed this quest.")


def _already_started(progress: QuestProgress) -> QuestStartRefusedError:
    if progress.status == QuestProgressStatus.COMPLETED:
        return QuestStartRefusedError("already_completed", "You have already completed this quest.")
    return QuestStartRefusedError("already_active", "This quest is already active.")


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _progress_by_quest(db: Session, user_id: int) -> dict[int, QuestProgress]:
    rows = db.scalars(select(QuestProgress).where(QuestProgress.user_id == user_id))
    return {row.quest_template_id: row for row in rows}


def _status_of(quest: QuestTemplate, progress: QuestProgress | None, story: StoryProgress) -> QuestStatus:
    if progress is not None:
        return QuestStatus.COMPLETED if progress.status == QuestProgressStatus.COMPLETED else QuestStatus.ACTIVE
    unlocked = is_unlocked(Conditions.model_validate(quest.prerequisites), story)
    return QuestStatus.AVAILABLE if unlocked else QuestStatus.LOCKED
