"""A quest's conversation: stored messages, read back only by the player who wrote them, and one
dialogue turn (player message -> AI analysis -> stored messages, learning records, story).

There is no separate session table: a player's quest_progress row for a quest is that quest's
dialogue session, so every message belongs to exactly one player through it. The NPC's opening
line is stored as the first message when the quest is started (services/quests.start_quest).
"""

import logging
from collections import Counter
from dataclasses import dataclass
from datetime import tzinfo
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.schema import Badge
from app.core.config import get_settings
from app.core.days import UTC
from app.engines.categories import SkillCategory
from app.engines.explanation import explanation_in
from app.engines.learning import (
    DetectedMistake,
    PracticeFocus,
    choose_practice_focus,
    record_message_analysis,
    skill_observations,
)
from app.engines.objectives import apply_objectives
from app.engines.prepositions import has_preposition
from app.engines.questions import has_question
from app.engines.story import StoryActionOutcome, StoryProgress, story_reaction
from app.engines.trust import trust_level
from app.models.content import Npc, QuestTemplate
from app.models.dialogue import PLAYER_MESSAGE_MAX_LENGTH, DialogueMessage, MessageRole
from app.models.learning import LanguageError, ObservationResult
from app.models.player import EnglishLevel, ExplanationLanguage
from app.models.quest_progress import QuestProgress, QuestProgressStatus
from app.services.ai.analysis import analyze_message
from app.services.ai.client import AiClient
from app.services.ai.prompts import (
    MAX_HISTORY_MESSAGES,
    DialogueContext,
    HistoryLine,
    NpcProfile,
    ObjectiveBrief,
    QuestBrief,
)
from app.services.ai.schemas import DialogueAnalysis
from app.services.badges import award_after
from app.services.learning import get_skill_scores
from app.services.locks import lock_player
from app.services.players import get_profile
from app.services.quests import get_active_quest
from app.services.story import apply_suggested_action, get_story_state, load_story_progress, made_decisions

logger = logging.getLogger("speakquest.dialogue")


class DialogueNotFoundError(Exception):
    """The quest does not exist or this player has never started it."""


class MessageRefusedError(Exception):
    """The message cannot be sent. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal["empty", "too_long", "no_active_quest", "no_character", "quest_changed"],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class DialogueTurn:
    """The result of one player message.

    When the AI was unavailable, status is "ai_unavailable", npc_reply is the safe fallback line
    and nothing was stored: the player can simply send the message again.
    """

    status: Literal["ok", "ai_unavailable"]
    quest_id: int
    npc_reply: str
    analysis: DialogueAnalysis | None = None
    player_message: DialogueMessage | None = None
    npc_message: DialogueMessage | None = None
    story: StoryActionOutcome | None = None
    # Every objective of the quest with its state after this message; empty when the AI was unavailable
    objectives: tuple["ObjectiveState", ...] = ()
    newly_met: tuple[str, ...] = ()
    # Why the AI was unavailable (an AiError reason such as "timeout" or "auth"); None when it answered
    ai_reason: str | None = None
    # Badges this message earned (#93)
    badges_earned: tuple[Badge, ...] = ()
    # The language the analysis' explanations were asked in (#133)
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR


@dataclass(frozen=True)
class ObjectiveState:
    id: str
    description: str
    met: bool


def get_history(db: Session, user_id: int, quest_id: int) -> list[DialogueMessage]:
    """The player's messages for one quest, oldest first."""
    progress_id = db.scalar(
        select(QuestProgress.id).where(QuestProgress.user_id == user_id, QuestProgress.quest_template_id == quest_id)
    )
    if progress_id is None:
        raise DialogueNotFoundError
    return _messages_of(db, progress_id)


def get_corrections(db: Session, user_id: int, message_ids: list[int]) -> dict[int, list[LanguageError]]:
    """The mistakes found in the given messages of this player, by message id, oldest first."""
    if not message_ids:
        return {}
    errors = db.scalars(
        select(LanguageError)
        .where(LanguageError.user_id == user_id, LanguageError.message_id.in_(message_ids))
        .order_by(LanguageError.id)
    )
    by_message: dict[int, list[LanguageError]] = {}
    for error in errors:
        by_message.setdefault(error.message_id, []).append(error)
    return by_message


MAX_SUMMARY_EXAMPLES = 3


@dataclass(frozen=True)
class ConversationSummary:
    """What the conversation of one quest showed, from stored data only."""

    messages_sent: int
    # Messages the NPC understood; communication is judged apart from grammar
    understood: int
    mistakes: int
    # The most frequent mistake category; None when there were no mistakes or two categories tie
    top_category: str | None
    # Up to MAX_SUMMARY_EXAMPLES corrections, one per category first (most frequent category first)
    examples: tuple[LanguageError, ...]


def get_summary(db: Session, user_id: int, quest_id: int) -> ConversationSummary:
    """Summarise the player's own conversation for a quest they started."""
    messages = [message for message in get_history(db, user_id, quest_id) if message.role == MessageRole.PLAYER]
    errors = [error for found in get_corrections(db, user_id, [m.id for m in messages]).values() for error in found]
    return summarize(messages, errors)


def summarize(messages: list[DialogueMessage], errors: list[LanguageError]) -> ConversationSummary:
    """Pure aggregation over already loaded player messages and their mistakes."""
    counts = Counter(error.category for error in errors)
    # Most frequent category first; the category name only makes ties deterministic
    ranked = sorted(counts, key=lambda category: (-counts[category], category))
    # Newest mistake first within a category, so the example is what the player did last
    newest = sorted(errors, key=lambda error: -error.id)
    one_each = [next(error for error in newest if error.category == category) for category in ranked]
    rest = [error for error in newest if error not in one_each]
    return ConversationSummary(
        messages_sent=len(messages),
        understood=sum(1 for message in messages if message.communication_success),
        mistakes=len(errors),
        top_category=ranked[0] if ranked and list(counts.values()).count(counts[ranked[0]]) == 1 else None,
        examples=tuple((one_each + rest)[:MAX_SUMMARY_EXAMPLES]),
    )


def learnable_analysis(analysis: DialogueAnalysis, message: str) -> DialogueAnalysis:
    """What of the AI's analysis of this message is evidence about the player's English (#125).

    A message the NPC did not understand has no known meaning, so any "correction" of it is the
    model's guess at what the player wanted to say. Neither its mistakes nor its correct uses
    are kept: they are not shown, stored or counted in any skill. The feedback stays: it tells the
    player why the message was not understood (#120).

    A message without any preposition is no evidence of using them well, whatever the AI says (#172).
    A mistake stays: the preposition can be what is missing ("I listen music").
    In the same way, a message without a question is no evidence of forming questions well.
    """
    if not analysis.communication_success:
        return analysis.model_copy(update={"detected_errors": [], "correctly_used": []})
    unearned = set()
    if not has_preposition(message):
        unearned.add(SkillCategory.PREPOSITIONS)
    if not has_question(message):
        unearned.add(SkillCategory.QUESTION_FORMATION)
    if unearned.isdisjoint(analysis.correctly_used):
        return analysis
    used = [category for category in analysis.correctly_used if category not in unearned]
    return analysis.model_copy(update={"correctly_used": used})


def explained_in(analysis: DialogueAnalysis, language: ExplanationLanguage) -> DialogueAnalysis:
    """The analysis with every explanation in the player's language, whatever language the AI used."""
    errors = []
    for error in analysis.detected_errors:
        explanation = explanation_in(language, error.explanation, error.category)
        if explanation != error.explanation:
            # Never the text: only that it happened, and for what
            logger.warning("ai explained in another language wanted=%s category=%s", language, error.category)
        errors.append(error.model_copy(update={"explanation": explanation}))
    return analysis.model_copy(update={"detected_errors": errors})


def _mistakes(
    analysis: DialogueAnalysis, language: ExplanationLanguage = ExplanationLanguage.TR
) -> list[DetectedMistake]:
    return [
        DetectedMistake(e.category, e.original, e.corrected, e.explanation, language) for e in analysis.detected_errors
    ]


def well_used(analysis: DialogueAnalysis) -> list[SkillCategory]:
    """The skills to praise under the message (#120): what the Learning Engine counts as a correct
    use, so a skill with a mistake in the same message is never praised next to its correction."""
    results = skill_observations(_mistakes(analysis), analysis.correctly_used)
    return [category for category in SkillCategory if results.get(category) == ObservationResult.CORRECT]


def send_message(
    db: Session,
    user_id: int,
    text: str,
    client: AiClient | None,
    practice: bool = False,
    zone: tzinfo = UTC,
) -> DialogueTurn:
    """Answer one player message in the active quest.

    practice: the player sends a corrected sentence again ("Write it correctly"). The NPC answers
    and the story goes on as usual, but the message does not count in any skill score (#120).

    The AI only analyses and suggests. Everything that changes the game happens here, in one
    transaction, and only after the AI reply was validated: both messages are stored, the Learning
    Engine records the mistakes, and the Story Engine accepts or refuses the suggested action.
    If the AI fails, nothing is stored and nothing changes. A message that was not understood is
    stored, but teaches the Learning Engine nothing (learnable_analysis).

    The AI call can take many seconds, so no transaction (and no database connection) is held
    while it runs. Afterwards the player and the quest's progress row are locked, in that order
    (services/locks.py), and the row is read again: objectives met by
    another message in the meantime are kept, and if the quest was completed, reset or deleted
    meanwhile, nothing is written and MessageRefusedError("quest_changed") is raised.
    """
    text = text.strip()
    if not text:
        raise MessageRefusedError("empty", "Write a message first.")
    if len(text) > PLAYER_MESSAGE_MAX_LENGTH:
        raise MessageRefusedError("too_long", f"Keep your message under {PLAYER_MESSAGE_MAX_LENGTH} characters.")
    profile = get_profile(db, user_id)
    if profile is None:
        raise MessageRefusedError("no_character", "Create your character first.")
    active = get_active_quest(db, user_id)
    if active is None:
        raise MessageRefusedError("no_active_quest", "Start a quest before talking to someone.")

    quest, progress_id = active.quest, active.progress.id
    # Read once and used for both the prompt and the stored mistakes: the player may change the
    # setting while the AI answers, and the explanation must be labelled with the language it was asked in
    language = ExplanationLanguage(profile.explanation_language)
    context = _dialogue_context(db, user_id, quest, active.progress, EnglishLevel(profile.english_level), language)
    # Read-only so far: end the transaction so the connection goes back to the pool during the call
    db.rollback()
    result = analyze_message(client, context, text, budget_seconds=get_settings().ai_message_budget_seconds)
    if not result.ok:
        return DialogueTurn(
            status="ai_unavailable", quest_id=quest.id, npc_reply=result.npc_reply, ai_reason=result.reason
        )

    analysis = explained_in(learnable_analysis(result.analysis, text), language)
    lock_player(db, user_id)
    progress = _lock_active_progress(db, progress_id)
    if progress is None:
        db.rollback()
        raise MessageRefusedError(
            "quest_changed", "This quest changed while your message was on its way. Nothing was saved."
        )
    player_message = DialogueMessage(
        quest_progress_id=progress.id,
        role=MessageRole.PLAYER,
        text=text,
        communication_success=analysis.communication_success,
        feedback=analysis.feedback,
        correctly_used=[category.value for category in well_used(analysis)],
        practice=practice,
    )
    db.add(player_message)
    db.flush()
    record_message_analysis(
        db,
        user_id,
        player_message.id,
        mistakes=_mistakes(analysis, language),
        correctly_used=analysis.correctly_used,
        practice=practice,
    )
    # Only a suggestion: the Story Engine checks it against the quest's allowed actions
    story = apply_suggested_action(db, user_id, quest, analysis.suggested_story_action, progress)
    outcome = apply_objectives(
        [objective["id"] for objective in quest.objectives],
        progress.objectives_met,
        analysis.objectives_met,
        analysis.communication_success,
    )
    if outcome.unknown:
        # Ids only (capped), never the reply: the AI named objectives this quest does not have
        logger.warning("ai reported unknown objective ids quest=%s ids=%s", quest.slug, list(outcome.unknown[:5]))
    if outcome.newly_met:
        # A new list, so SQLAlchemy sees the JSON column change
        progress.objectives_met = list(outcome.met)
    npc_message = DialogueMessage(
        quest_progress_id=progress.id,
        role=MessageRole.NPC,
        text=analysis.npc_reply,
        reaction=story_reaction(story, quest.npc.name),
        trust_change=story.trust_change,
    )
    db.add(npc_message)
    db.commit()
    badges = award_after(db, user_id, zone)
    return DialogueTurn(
        status="ok",
        quest_id=quest.id,
        npc_reply=analysis.npc_reply,
        analysis=analysis,
        explanation_language=language,
        player_message=player_message,
        npc_message=npc_message,
        story=story,
        objectives=tuple(
            ObjectiveState(objective["id"], objective["description"], objective["id"] in outcome.met)
            for objective in quest.objectives
        ),
        newly_met=outcome.newly_met,
        badges_earned=badges,
    )


def _lock_active_progress(db: Session, progress_id: int) -> QuestProgress | None:
    """The quest's progress row, locked until commit and read fresh; None when it is no longer an
    active quest (completed, reset or deleted while the AI was answering)."""
    progress = db.execute(
        select(QuestProgress)
        .where(QuestProgress.id == progress_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if progress is None or progress.status != QuestProgressStatus.ACTIVE:
        return None
    return progress


def _dialogue_context(
    db: Session,
    user_id: int,
    quest: QuestTemplate,
    progress: QuestProgress,
    level: EnglishLevel,
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR,
) -> DialogueContext:
    """Only what the prompt needs: no ids, e-mails or other players ever reach the AI."""
    npc: Npc = quest.npc
    recent = _messages_of(db, progress.id)[-MAX_HISTORY_MESSAGES:]
    return DialogueContext(
        # The quest's own facts are added, so story events reach the NPC only in their own quest
        npc=NpcProfile(npc.name, npc.role, npc.personality, npc.speaking_style, (*npc.knows, *quest.npc_knows)),
        quest=QuestBrief(
            title=quest.title,
            summary=quest.summary,
            objectives=tuple(
                ObjectiveBrief(objective["id"], objective["description"]) for objective in quest.objectives
            ),
            allowed_story_actions=tuple(quest.allowed_story_actions),
            local_phrases=tuple(note["phrase"] for note in quest.culture_notes or []),
        ),
        level=level,
        story_summary=_story_summary(db, user_id, npc),
        history=tuple(HistoryLine(speaker=m.role, text=m.text) for m in recent),
        objectives_met=tuple(progress.objectives_met),
        practice_focus=practice_focus(db, user_id, quest, level).category,
        explanation_language=explanation_language,
    )


def practice_focus(db: Session, user_id: int, quest: QuestTemplate, level: EnglishLevel) -> PracticeFocus:
    """The structure this player should practise in this quest's conversation (#20)."""
    scene_skills = [SkillCategory(skill) for skill in quest.target_skills]
    return choose_practice_focus(get_skill_scores(db, user_id), level, scene_skills)


def _story_summary(db: Session, user_id: int, npc: Npc) -> str:
    """A few plain sentences about the story so far, without spoilers of what comes next.

    The most useful facts come first, since the prompt keeps only the start of a long summary: how
    the NPC feels about the player, then the player's decisions (#123), this NPC's own first, and
    last the quests already done.
    """
    state = get_story_state(db, user_id)
    progress: StoryProgress = load_story_progress(db, user_id)
    sentences = [f"Chapter {state.chapter if state else 1}.", _feeling(npc, progress.trust.get(npc.slug, 0))]
    decisions = made_decisions(db, user_id)
    # sorted() keeps the order the decisions were made in within each group
    for decision in sorted(decisions, key=lambda made: npc.slug not in made.npcs):
        sentences.append(decision.note)
    if progress.completed_quests:
        titles = db.scalars(
            select(QuestTemplate.title)
            .where(QuestTemplate.slug.in_(progress.completed_quests))
            .order_by(QuestTemplate.chapter, QuestTemplate.id)
        )
        sentences.append(f"The player has already done: {', '.join(titles)}.")
    return " ".join(sentences)


def _feeling(npc: Npc, trust: int) -> str:
    level = trust_level(trust)
    if level == "friend":
        return f"{npc.name} trusts the player and sees them as a friend."
    if level == "acquaintance":
        return f"{npc.name} knows the player a little and likes them."
    return f"{npc.name} has only just met the player."


def _messages_of(db: Session, quest_progress_id: int) -> list[DialogueMessage]:
    # Ordered by id, not created_at: two messages saved in the same request share a timestamp
    return list(
        db.scalars(
            select(DialogueMessage)
            .where(DialogueMessage.quest_progress_id == quest_progress_id)
            .order_by(DialogueMessage.id)
        )
    )
