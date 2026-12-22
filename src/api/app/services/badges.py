"""Badges, the daily streak (#93) and the weekly goal (#141): reads the player's numbers and stores
newly earned badges.

Everything is worked out from data the game already keeps (messages, mistakes, quests, trust,
the story's ending, answers in the reading corner), so nothing can fall out of sync and resetting the game resets the streak too.
A practice day is a day in the player's time zone (core/days.py) on which they sent at least one
message to an NPC; logging in alone does not count.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone, tzinfo
from functools import lru_cache

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.content.reading import reading_bank
from app.content.schema import Badge, load_badges
from app.core.days import UTC, local_day, today_in
from app.engines.badges import (
    PlayerStats,
    Streak,
    WeekProgress,
    is_earned,
    progress_towards,
    streak_of,
    week_of,
)
from app.engines.reading import is_understood
from app.models.badge import PlayerBadge
from app.models.dialogue import DialogueMessage, MessageRole
from app.models.learning import LanguageError
from app.models.player import PlayerProfile
from app.models.quest_progress import QuestProgress, QuestProgressStatus
from app.models.reading import ReadingAnswer
from app.models.story import NpcRelationship, StoryState
from app.services.locks import lock_player

logger = logging.getLogger("speakquest.badges")


@lru_cache(maxsize=1)
def badge_catalog() -> tuple[Badge, ...]:
    """The badges of app/content/badges.json, read and validated once per process."""
    return load_badges()


@dataclass(frozen=True)
class BadgeState:
    badge: Badge
    earned_at: datetime | None
    progress: int

    @property
    def earned(self) -> bool:
        return self.earned_at is not None


@dataclass(frozen=True)
class BadgeOverview:
    streak: Streak
    badges: tuple[BadgeState, ...]
    # None when the player has not chosen a weekly goal
    week: WeekProgress | None


def player_stats(db: Session, user_id: int, today: date, zone: tzinfo = UTC) -> PlayerStats:
    mine = QuestProgress.user_id == user_id
    player_messages = (
        select(DialogueMessage)
        .join(QuestProgress, QuestProgress.id == DialogueMessage.quest_progress_id)
        .where(mine, DialogueMessage.role == MessageRole.PLAYER)
    ).subquery()

    sent_at = db.scalars(select(player_messages.c.created_at)).all()
    clean = db.scalar(
        select(func.count())
        .select_from(player_messages)
        .where(
            player_messages.c.communication_success.is_(True),
            # A corrected sentence sent again is the game's sentence, not the player's clean one
            player_messages.c.practice.is_(False),
            ~exists().where(LanguageError.message_id == player_messages.c.id),
        )
    )
    completed = db.scalar(
        select(func.count()).select_from(QuestProgress).where(mine, QuestProgress.status == QuestProgressStatus.COMPLETED)
    )
    best_trust = db.scalar(select(func.max(NpcRelationship.trust)).where(NpcRelationship.user_id == user_id))
    ending = db.scalar(select(StoryState.ending).where(StoryState.user_id == user_id))
    practice_days = frozenset(local_day(moment, zone) for moment in sent_at)
    return PlayerStats(
        messages_sent=len(sent_at),
        clean_messages=clean or 0,
        quests_completed=completed or 0,
        streak=streak_of(practice_days, today),
        practice_days=practice_days,
        best_npc_trust=best_trust or 0,
        ending_reached=ending is not None,
        texts_understood=_texts_understood(db, user_id),
    )


def _texts_understood(db: Session, user_id: int) -> int:
    """Texts of the reading corner with every question answered and most of them right. An answer to
    a question that has changed since does not count, as on the shelf."""
    rows = db.execute(
        select(ReadingAnswer.text_id, ReadingAnswer.question_id, ReadingAnswer.correct).where(
            ReadingAnswer.user_id == user_id
        )
    )
    correct = {(text_id, question_id): is_right for text_id, question_id, is_right in rows}
    if not correct:
        return 0
    count = 0
    for text in reading_bank().texts:
        results = [correct.get((text.id, key)) for key in text.keys.values()]
        count += None not in results and is_understood(sum(results), len(results))
    return count


def award_new_badges(
    db: Session, user_id: int, today: date | None = None, zone: tzinfo = UTC
) -> tuple[Badge, ...]:
    """Store every badge the player has earned but does not have yet, and return those.

    Called after a message, a completed quest or a finished text has been committed. A badge is never taken away.
    Two requests that finish together may both find the same new badge: the insert skips a row
    that already exists, so only the request that really stored it reports it.
    """
    # Counted and stored under the lock: a reset in between would leave a badge for deleted progress
    lock_player(db, user_id)
    stats = player_stats(db, user_id, today or today_in(zone), zone)
    owned = set(db.scalars(select(PlayerBadge.badge_slug).where(PlayerBadge.user_id == user_id)))
    stored = []
    for badge in badge_catalog():
        if badge.slug in owned or not is_earned(stats, badge.criterion.type, badge.criterion.threshold):
            continue
        if _insert_once(db, user_id, badge.slug):
            stored.append(badge)
    db.commit()
    return tuple(stored)


def award_after(db: Session, user_id: int, zone: tzinfo = UTC) -> tuple[Badge, ...]:
    """award_new_badges for the end of a request whose own change is already committed.

    A badge is a bonus: if storing it fails, the message or the quest must still succeed. Nothing
    is lost, because the next message, quest or badge page awards whatever is still missing.
    """
    try:
        return award_new_badges(db, user_id, zone=zone)
    except SQLAlchemyError:
        db.rollback()
        logger.warning("badges could not be awarded user=%s", user_id, exc_info=True)
        return ()


def badge_overview(
    db: Session, user_id: int, today: date | None = None, zone: tzinfo = UTC
) -> BadgeOverview:
    """Every badge with its state and progress, the streak and the week's goal. Catches up on missing badges first
    (for example ones earned before badges existed)."""
    today = today or today_in(zone)
    award_new_badges(db, user_id, today, zone)
    stats = player_stats(db, user_id, today, zone)
    earned = dict(
        db.execute(select(PlayerBadge.badge_slug, PlayerBadge.earned_at).where(PlayerBadge.user_id == user_id)).all()
    )
    goal = db.scalar(select(PlayerProfile.weekly_goal).where(PlayerProfile.user_id == user_id))
    return BadgeOverview(
        streak=stats.streak,
        week=week_of(stats.practice_days, today, goal) if goal is not None else None,
        badges=tuple(
            BadgeState(
                badge=badge,
                earned_at=_as_aware(earned[badge.slug]) if badge.slug in earned else None,
                progress=progress_towards(stats, badge.criterion.type, badge.criterion.threshold),
            )
            for badge in badge_catalog()
        ),
    )


def _insert_once(db: Session, user_id: int, slug: str) -> bool:
    insert = postgresql_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = (
        insert(PlayerBadge)
        .values(user_id=user_id, badge_slug=slug, earned_at=datetime.now(timezone.utc))
        .on_conflict_do_nothing(index_elements=["user_id", "badge_slug"])
        # RETURNING gives the new id, or nothing when the row already existed. rowcount is not
        # reliable here: through the ORM it was -1 on PostgreSQL even for a stored row.
        .returning(PlayerBadge.id)
    )
    return db.execute(statement).scalar_one_or_none() is not None


def _as_aware(value: datetime) -> datetime:
    # SQLite returns naive datetimes; PostgreSQL returns them with a time zone (both are UTC)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
