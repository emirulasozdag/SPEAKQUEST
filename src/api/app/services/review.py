"""The review deck, the player's London words and the rule cards (#121).

The deck's rules are in engines/review.py; this module loads the player's mistakes and review
states (always filtered by the logged-in player's user_id) and stores the result of an answer.
"""

from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from sqlalchemy import func, insert, literal, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.content.schema import RuleCard, chapter_title, load_rules
from app.engines.categories import SkillCategory
from app.engines.review import (
    Card,
    CardMistake,
    Deck,
    ReviewState,
    build_cards,
    build_deck,
    can_be_card,
    card_key,
    corrected_sentence,
    is_correct_answer,
    next_state,
)
from app.models.content import Location, QuestTemplate
from app.models.dialogue import DialogueMessage
from app.models.learning import LanguageError, ReviewCard
from app.models.quest_progress import QuestProgress
from app.services.conversations import conversation_title, message_owner, with_place
from app.services.locks import lock_player


class CardNotFound(Exception):
    """No mistake of this player has that id, or it cannot be a card."""


class CardNotToday(Exception):
    """The card is not in today's deck: answered already, due later, learned or over today's limit."""


def load_card_mistakes(db: Session, user_id: int) -> list[CardMistake]:
    """Every mistake of the player, oldest first (build_cards leaves out those that cannot be cards),
    from quests and free chats (#139). Mistakes in practice messages (#120) are left out: their
    sentence is the game's correction, not the player's own words."""
    rows = db.execute(
        with_place(
            select(LanguageError, DialogueMessage.text, conversation_title()).join(
                DialogueMessage, DialogueMessage.id == LanguageError.message_id
            )
        )
        # The message's conversation must be the player's too, not only the mistake row
        .where(
            LanguageError.user_id == user_id,
            message_owner(user_id),
            DialogueMessage.practice.is_(False),
        )
        .order_by(LanguageError.id)
    )
    rows = list(rows)
    of_message: dict[int, list[LanguageError]] = {}
    for error, _, _ in rows:
        of_message.setdefault(error.message_id, []).append(error)

    def pairs(error: LanguageError, before: bool) -> tuple[tuple[str, str], ...]:
        return tuple(
            (other.original, other.corrected)
            for other in of_message[error.message_id]
            if (other.id < error.id if before else other.id > error.id)
        )

    return [
        CardMistake(
            error_id=error.id,
            category=SkillCategory(error.category),
            original=error.original,
            corrected=error.corrected,
            explanation=error.explanation,
            sentence=sentence,
            quest_title=title,
            explanation_language=error.explanation_language,
            before=pairs(error, before=True),
            after=pairs(error, before=False),
        )
        for error, sentence, title in rows
    ]


def _as_state(row: ReviewCard) -> ReviewState:
    return ReviewState(
        streak=row.streak,
        due_on=row.due_on,
        last_reviewed_on=row.last_reviewed_on,
        reviews=row.reviews,
        correct_reviews=row.correct_reviews,
    )


def load_states(db: Session, user_id: int) -> dict[str, ReviewState]:
    rows = db.scalars(select(ReviewCard).where(ReviewCard.user_id == user_id))
    return {row.card_key: _as_state(row) for row in rows}


def get_cards(db: Session, user_id: int) -> list[Card]:
    return build_cards(load_card_mistakes(db, user_id), load_states(db, user_id))


def get_deck(db: Session, user_id: int, today: date) -> Deck:
    return build_deck(get_cards(db, user_id), today)


@dataclass(frozen=True)
class AnswerResult:
    correct: bool
    mistake: CardMistake
    # The player's sentence with every mistake corrected; None when this one is not quoted in it
    corrected_sentence: str | None
    state: ReviewState
    # Cards still waiting in today's deck after this answer
    left_today: int


def answer_card(db: Session, user_id: int, error_id: int, answer: str, today: date) -> AnswerResult:
    """Check the player's answer to the card of this mistake and schedule its next review.

    Any of the player's mistakes behind the card names it, so a page opened before the same
    mistake was made again still answers the right card; the answer is checked against the
    sentence of the mistake the page showed. Raises CardNotFound or CardNotToday.
    """
    lock_player(db, user_id)
    mistakes = load_card_mistakes(db, user_id)
    asked = next((mistake for mistake in mistakes if mistake.error_id == error_id), None)
    if asked is None or not can_be_card(asked.original, asked.corrected):
        raise CardNotFound
    rows = {row.card_key: row for row in db.scalars(select(ReviewCard).where(ReviewCard.user_id == user_id))}
    deck = build_deck(build_cards(mistakes, {key: _as_state(row) for key, row in rows.items()}), today)
    key = card_key(asked.category, asked.original, asked.corrected)
    if not any(card.key == key for card in deck.today):
        raise CardNotToday

    correct = is_correct_answer(answer, asked)
    row = rows.get(key)
    before = _as_state(row) if row else None
    state = next_state(before, correct, today)
    values = {
        "streak": state.streak,
        "due_on": state.due_on,
        "last_reviewed_on": state.last_reviewed_on,
        "reviews": state.reviews,
        "correct_reviews": state.correct_reviews,
    }
    try:
        written = _write_state(db, user_id, key, asked, row, before, values)
        if written != 1:
            db.rollback()
            raise CardNotToday
        db.commit()
    except IntegrityError as error:
        db.rollback()
        # The first answer to a new card arrived twice at the same moment: the other one counted.
        # Any other broken rule is a real error and is not hidden behind a 409.
        if not _is_same_card_conflict(error):
            raise
        raise CardNotToday from None
    return AnswerResult(
        correct=correct,
        mistake=asked,
        corrected_sentence=corrected_sentence(asked),
        state=state,
        left_today=len(deck.today) - 1,
    )


def _write_state(
    db: Session,
    user_id: int,
    key: str,
    asked: CardMistake,
    row: ReviewCard | None,
    before: ReviewState | None,
    values: dict,
) -> int:
    """Store the card's new state; returns the number of rows written (1, or 0 when the card
    changed since it was read). Raises IntegrityError when another answer created the card first."""
    columns = ReviewCard.__table__.c
    if row is None:
        # Written only while the mistake still exists as it was shown: an answer that loaded the deck
        # before a game reset cannot bring the old card back afterwards, even if a new mistake row
        # got the same id (SQLite may reuse the ids of deleted rows)
        still_there = select(LanguageError.id).where(
            LanguageError.id == asked.error_id,
            LanguageError.user_id == user_id,
            LanguageError.category == asked.category.value,
            LanguageError.original == asked.original,
            LanguageError.corrected == asked.corrected,
        )
        written = db.execute(
            insert(ReviewCard).from_select(
                ["user_id", "card_key", *values],
                select(
                    literal(user_id, columns.user_id.type),
                    literal(key, columns.card_key.type),
                    *(literal(value, columns[name].type) for name, value in values.items()),
                ).where(still_there.exists()),
            )
            # Counted from the rows returned: for INSERT ... SELECT PostgreSQL's driver reports -1
            .returning(ReviewCard.id)
        ).all()
        return len(written)
    # Only if nobody answered the card since it was read: the count of reviews is its version. The
    # player and the key are checked too, in case the row id now belongs to another card.
    return db.execute(
        update(ReviewCard)
        .where(
            ReviewCard.id == row.id,
            ReviewCard.user_id == user_id,
            ReviewCard.card_key == key,
            ReviewCard.reviews == before.reviews,
            ReviewCard.last_reviewed_on == before.last_reviewed_on,
        )
        .values(**values, updated_at=func.now())
        .execution_options(synchronize_session=False)
    ).rowcount


def _is_same_card_conflict(error: IntegrityError) -> bool:
    """Whether the error is the one-row-per-card rule: PostgreSQL names the constraint, SQLite the
    columns."""
    text = str(error.orig)
    return "uq_review_cards_user_key" in text or "review_cards.user_id, review_cards.card_key" in text


# --- My words: the London notes of the quests the player has played -------------------------


@dataclass(frozen=True)
class QuestWords:
    quest_id: int
    quest_title: str
    chapter: int
    chapter_title: str | None
    location_name: str
    # [{"phrase": ..., "note": ...}] as in the quest's content
    notes: list[dict]


def get_words(db: Session, user_id: int) -> list[QuestWords]:
    """The London notes of every quest the player has started or finished, in the order they were
    started. A locked or untouched quest's notes stay hidden, as in the game itself."""
    rows = db.execute(
        select(QuestTemplate, Location.name)
        .join(QuestProgress, QuestProgress.quest_template_id == QuestTemplate.id)
        .join(Location, Location.id == QuestTemplate.location_id)
        .where(QuestProgress.user_id == user_id)
        .order_by(QuestProgress.started_at, QuestProgress.id)
    )
    return [
        QuestWords(
            quest_id=quest.id,
            quest_title=quest.title,
            chapter=quest.chapter,
            chapter_title=chapter_title(quest.chapter),
            location_name=location,
            notes=list(quest.culture_notes or []),
        )
        for quest, location in rows
        if quest.culture_notes
    ]


# --- Rule cards -------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def rule_cards() -> tuple[RuleCard, ...]:
    """The cards of app/content/rules.json, read and validated once per process."""
    return load_rules()
