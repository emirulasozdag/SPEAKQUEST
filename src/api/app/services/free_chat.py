"""Free chats (#139): after a quest, the player can talk again with its NPC, with no goals.

A chat gives no XP, trust, story flags or decisions, and the AI's story suggestion is ignored. The
English is treated exactly as in a quest: the same analysis, corrections and skill scores. The
ending, the chapter and the number of completed quests come from quest_progress only, so a chat
can never change them.

Rules (engines/free_chat.py and the decision in #139):
- only with the NPC of a quest the player completed;
- never while a quest is active, and starting a quest ends an open chat;
- one open chat per player (a partial unique index decides races);
- after MAX_CHAT_MESSAGES player messages the NPC says goodbye and the chat ends; the player can
  end it earlier.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.engines.categories import SkillCategory
from app.engines.free_chat import chat_partners, chat_topic, next_turn
from app.engines.learning import choose_practice_focus, record_message_analysis
from app.models.content import Npc, QuestTemplate
from app.models.dialogue import PLAYER_MESSAGE_MAX_LENGTH, DialogueMessage, MessageRole
from app.models.free_chat import FreeChat, FreeChatStatus
from app.models.player import EnglishLevel, ExplanationLanguage
from app.models.quest_progress import QuestProgress, QuestProgressStatus
from app.services.ai.analysis import analyze_message
from app.services.ai.client import AiClient
from app.services.ai.prompts import MAX_HISTORY_MESSAGES, DialogueContext, HistoryLine, NpcProfile, QuestBrief
from app.services.ai.schemas import DialogueAnalysis
from app.services.dialogue import (
    ConversationSummary,
    _mistakes,
    _story_summary,
    get_corrections,
    explained_in,
    learnable_analysis,
    summarize,
    well_used,
)
from app.services.learning import get_skill_scores
from app.services.locks import lock_player
from app.services.players import get_profile
from app.services.quests import get_active_quest

# What the NPC brings up first, by topic. Fixed lines, so opening a chat never waits for the AI.
OPENING_QUESTIONS = {
    SkillCategory.PRESENT_SIMPLE: "What do you usually do at the weekend?",
    SkillCategory.PAST_SIMPLE: "What did you do yesterday?",
    SkillCategory.QUESTION_FORMATION: "What would you like to ask me about London?",
    SkillCategory.PREPOSITIONS: "Where do you usually have lunch?",
    SkillCategory.VOCABULARY_USAGE: "What is your neighbourhood like?",
}

# The scene the prompt describes in place of a quest
CHAT_SUMMARY = (
    "A relaxed conversation with someone the player has met before. Chat naturally about everyday life, "
    "London, the player's week or their plans. Be friendly and curious. Only mention shared experiences "
    "that the story so far or the conversation supports. Do not invent past events, give the player tasks, "
    "set new goals or announce changes to the story."
)


class ChatNotFoundError(Exception):
    """This player has no chat with that id."""


class ChatRefusedError(Exception):
    """The chat cannot be started or written to. `reason` is stable, `message` is for the player."""

    def __init__(
        self,
        reason: Literal[
            "no_character", "not_met", "quest_active", "another_chat", "finished", "empty", "too_long", "chat_changed"
        ],
        message: str,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class ChatPartner:
    npc: Npc
    # Whether the player is in an open chat with this NPC right now
    open_chat_id: int | None


@dataclass(frozen=True)
class ChatOptions:
    partners: tuple[ChatPartner, ...]
    # The skill the Learning Engine suggests for every chat (engines.learning.choose_practice_focus)
    suggested_topic: SkillCategory
    # Chats cannot start while a quest is active
    quest_active: bool


@dataclass(frozen=True)
class ChatTurn:
    """The result of one player message in a chat; like services.dialogue.DialogueTurn without the
    story, goals and badges. When the AI was unavailable nothing was stored."""

    status: Literal["ok", "ai_unavailable"]
    chat: FreeChat
    npc_reply: str
    analysis: DialogueAnalysis | None = None
    player_message: DialogueMessage | None = None
    npc_message: DialogueMessage | None = None
    ai_reason: str | None = None
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR


def suggested_topic(db: Session, user_id: int, level: EnglishLevel) -> SkillCategory:
    # No scene skills: in a chat only the player's own evidence chooses, else the engine's default
    return choose_practice_focus(get_skill_scores(db, user_id), level, []).category


def get_options(db: Session, user_id: int) -> ChatOptions | None:
    """Who the player can chat with and the suggested topic; None without a character."""
    profile = get_profile(db, user_id)
    if profile is None:
        return None
    npcs = _partner_npcs(db, user_id)
    open_chat = _open_chat(db, user_id)
    return ChatOptions(
        partners=tuple(
            ChatPartner(npc, open_chat.id if open_chat and open_chat.npc_id == npc.id else None) for npc in npcs
        ),
        suggested_topic=suggested_topic(db, user_id, EnglishLevel(profile.english_level)),
        quest_active=get_active_quest(db, user_id) is not None,
    )


def start_chat(db: Session, user_id: int, npc_slug: str, topic: SkillCategory | None = None) -> FreeChat:
    """Open a chat with an NPC the player knows from a completed quest; the NPC speaks first.

    The player's row is locked first, as start_quest and a reset do: every check below sees a quest
    started or a reset made at the same moment, and none of them can run between the checks and
    the commit."""
    lock_player(db, user_id)
    profile = get_profile(db, user_id)
    if profile is None:
        raise ChatRefusedError("no_character", "Create your character first.")
    npc = next((npc for npc in _partner_npcs(db, user_id) if npc.slug == npc_slug), None)
    if npc is None:
        raise ChatRefusedError("not_met", "You can chat with someone after you finish a quest with them.")
    if get_active_quest(db, user_id) is not None:
        raise ChatRefusedError("quest_active", "Finish your active quest first, then come back for a chat.")
    if _open_chat(db, user_id) is not None:
        raise ChatRefusedError("another_chat", "You are already in a chat. Finish it before you start another one.")

    chosen = chat_topic(suggested_topic(db, user_id, EnglishLevel(profile.english_level)), topic)
    chat = FreeChat(user_id=user_id, npc_id=npc.id, topic=chosen.value, status=FreeChatStatus.ACTIVE)
    db.add(chat)
    try:
        db.flush()
        db.add(
            DialogueMessage(
                free_chat_id=chat.id,
                role=MessageRole.NPC,
                text=f"Hello again! It's nice to see you. {OPENING_QUESTIONS[chosen]}",
            )
        )
        # Read back before the commit lets a waiting reset go ahead and delete the row
        db.refresh(chat)
        db.commit()
    except IntegrityError:
        # Another request opened a chat at the same moment: the unique index let only one through
        db.rollback()
        raise ChatRefusedError(
            "another_chat", "You are already in a chat. Finish it before you start another one."
        ) from None
    return chat


def send_chat_message(
    db: Session, user_id: int, chat_id: int, text: str, client: AiClient | None, practice: bool = False
) -> ChatTurn:
    """Answer one player message in an open chat.

    Like services.dialogue.send_message: no transaction is held during the AI call; afterwards the
    chat row is locked and read again, and the message is stored only if the chat is still open and
    no other message was stored meanwhile (otherwise "chat_changed", and nothing is saved).
    """
    text = text.strip()
    if not text:
        raise ChatRefusedError("empty", "Write a message first.")
    if len(text) > PLAYER_MESSAGE_MAX_LENGTH:
        raise ChatRefusedError("too_long", f"Use {PLAYER_MESSAGE_MAX_LENGTH} characters or fewer.")
    profile = get_profile(db, user_id)
    if profile is None:
        raise ChatRefusedError("no_character", "Create your character first.")
    chat = _own_chat(db, user_id, chat_id)
    if chat.status != FreeChatStatus.ACTIVE:
        raise ChatRefusedError("finished", "This chat has ended. Start a new one to talk again.")

    turn = next_turn(chat.player_messages)
    language = ExplanationLanguage(profile.explanation_language)
    context = _chat_context(db, user_id, chat, EnglishLevel(profile.english_level), language, turn.closing)
    seen = chat.player_messages
    db.rollback()
    result = analyze_message(client, context, text, budget_seconds=get_settings().ai_message_budget_seconds)
    if not result.ok:
        chat = _own_chat(db, user_id, chat_id)
        return ChatTurn(status="ai_unavailable", chat=chat, npc_reply=result.npc_reply, ai_reason=result.reason)

    analysis = explained_in(learnable_analysis(result.analysis, text), language)
    # The player first, then the chat: the order a reset and start_quest use, so they never wait
    # for each other the other way round (the mistakes written below point at the player's row)
    lock_player(db, user_id)
    locked = db.execute(
        select(FreeChat)
        .where(FreeChat.id == chat_id, FreeChat.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if locked is None or locked.status != FreeChatStatus.ACTIVE or locked.player_messages != seen:
        db.rollback()
        raise ChatRefusedError(
            "chat_changed", "This chat changed while your message was on its way. Nothing was saved."
        )
    player_message = DialogueMessage(
        free_chat_id=locked.id,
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
    npc_message = DialogueMessage(free_chat_id=locked.id, role=MessageRole.NPC, text=analysis.npc_reply)
    db.add(npc_message)
    locked.player_messages = turn.player_messages
    if turn.closing:
        locked.status = FreeChatStatus.FINISHED
        locked.finished_at = datetime.now(timezone.utc)
    db.commit()
    return ChatTurn(
        status="ok",
        chat=locked,
        npc_reply=analysis.npc_reply,
        analysis=analysis,
        player_message=player_message,
        npc_message=npc_message,
        explanation_language=language,
    )


def finish_chat(db: Session, user_id: int, chat_id: int) -> FreeChat:
    """End a chat now. Ending one that has already ended changes nothing."""
    _own_chat(db, user_id, chat_id)
    db.execute(
        update(FreeChat)
        .where(FreeChat.id == chat_id, FreeChat.user_id == user_id, FreeChat.status == FreeChatStatus.ACTIVE)
        .values(status=FreeChatStatus.FINISHED, finished_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return _own_chat(db, user_id, chat_id, fresh=True)


def list_chats(db: Session, user_id: int) -> list[FreeChat]:
    """The player's chats, newest first. One that ended before the player said anything is left out:
    it holds only the NPC's greeting."""
    return list(
        db.scalars(
            select(FreeChat)
            .where(
                FreeChat.user_id == user_id,
                or_(FreeChat.status == FreeChatStatus.ACTIVE, FreeChat.player_messages > 0),
            )
            .options(selectinload(FreeChat.npc))
            .order_by(FreeChat.id.desc())
        )
    )


@dataclass(frozen=True)
class ChatTranscript:
    chat: FreeChat
    messages: list[DialogueMessage]
    summary: ConversationSummary


def get_chat(db: Session, user_id: int, chat_id: int) -> ChatTranscript:
    """One chat with its messages, oldest first, and what it showed."""
    chat = _own_chat(db, user_id, chat_id)
    messages = _messages_of(db, chat.id)
    said = [message for message in messages if message.role == MessageRole.PLAYER]
    errors = [error for found in get_corrections(db, user_id, [m.id for m in said]).values() for error in found]
    return ChatTranscript(chat, messages, summarize(said, errors))


def _own_chat(db: Session, user_id: int, chat_id: int, fresh: bool = False) -> FreeChat:
    query = select(FreeChat).where(FreeChat.id == chat_id, FreeChat.user_id == user_id)
    if fresh:
        query = query.execution_options(populate_existing=True)
    chat = db.scalar(query.options(selectinload(FreeChat.npc)))
    if chat is None:
        raise ChatNotFoundError
    return chat


def _open_chat(db: Session, user_id: int) -> FreeChat | None:
    return db.scalar(select(FreeChat).where(FreeChat.user_id == user_id, FreeChat.status == FreeChatStatus.ACTIVE))


def _partner_npcs(db: Session, user_id: int) -> list[Npc]:
    rows = db.execute(
        select(Npc)
        .join(QuestTemplate, QuestTemplate.npc_id == Npc.id)
        .join(QuestProgress, QuestProgress.quest_template_id == QuestTemplate.id)
        .where(QuestProgress.user_id == user_id, QuestProgress.status == QuestProgressStatus.COMPLETED)
        .order_by(QuestProgress.completed_at, QuestProgress.id)
    ).scalars()
    npcs = list(rows)
    by_slug = {npc.slug: npc for npc in npcs}
    return [by_slug[slug] for slug in chat_partners([npc.slug for npc in npcs])]


def _messages_of(db: Session, chat_id: int) -> list[DialogueMessage]:
    # Ordered by id: two messages saved in the same request share a timestamp
    return list(
        db.scalars(select(DialogueMessage).where(DialogueMessage.free_chat_id == chat_id).order_by(DialogueMessage.id))
    )


def _chat_context(
    db: Session,
    user_id: int,
    chat: FreeChat,
    level: EnglishLevel,
    language: ExplanationLanguage,
    closing: bool,
) -> DialogueContext:
    """Only what the prompt needs, as for a quest: the NPC, the story so far, the last lines."""
    npc: Npc = chat.npc
    recent = _messages_of(db, chat.id)[-MAX_HISTORY_MESSAGES:]
    return DialogueContext(
        npc=NpcProfile(npc.name, npc.role, npc.personality, npc.speaking_style, tuple(npc.knows)),
        # No goals, and "continue" is the only story action: a chat changes nothing in the story
        quest=QuestBrief(
            title=f"A chat with {npc.name}", summary=CHAT_SUMMARY, objectives=(), allowed_story_actions=("continue",)
        ),
        level=level,
        story_summary=_story_summary(db, user_id, npc),
        history=tuple(HistoryLine(speaker=m.role, text=m.text) for m in recent),
        practice_focus=SkillCategory(chat.topic),
        explanation_language=language,
        closing=closing,
    )
