"""Help with an NPC line the player did not understand (#137): said more simply, or in Turkish.

Only a reading aid. Nothing here touches skill scores, trust, story actions or quest objectives;
the only row written is the help itself, so the same line never needs the AI twice. A player can
only ask about lines of their own conversations.
"""

import time
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.content import Npc, QuestTemplate
from app.models.dialogue import DialogueMessage, HelpKind, MessageHelp, MessageRole
from app.models.player import EnglishLevel, PlayerProfile
from app.models.free_chat import FreeChat
from app.services.ai.client import AiClient
from app.services.conversations import message_owner, with_place
from app.services.ai.help import ask_for_help


class HelpNotFoundError(Exception):
    """The message does not exist or belongs to another player's conversation."""


class HelpRefusedError(Exception):
    """Help exists only for the character's lines, not for the player's own messages."""


@dataclass(frozen=True)
class LineHelp:
    """status "ok" with the text, or "ai_unavailable" with the AI's reason and nothing stored."""

    status: str
    message_id: int
    kind: HelpKind
    text: str | None = None
    ai_reason: str | None = None


@dataclass(frozen=True)
class _Line:
    message: DialogueMessage
    npc: str
    npc_slug: str
    level: EnglishLevel


def own_line(db: Session, user_id: int, message_id: int) -> _Line:
    """An NPC line of this player's conversations; the AI voices (speech.py) use it too."""
    # A line of the player's quests or free chats (#139)
    row = db.execute(
        with_place(select(DialogueMessage, func.coalesce(QuestTemplate.npc_id, FreeChat.npc_id)))
        .where(DialogueMessage.id == message_id, message_owner(user_id))
    ).first()
    level = db.scalar(select(PlayerProfile.english_level).where(PlayerProfile.user_id == user_id))
    if row is None or level is None:
        raise HelpNotFoundError
    message, npc_id = row
    npc = db.get(Npc, npc_id)
    if message.role != MessageRole.NPC:
        raise HelpRefusedError
    return _Line(message, npc.name, npc.slug, EnglishLevel(level))


def _stored(db: Session, message_id: int, kind: HelpKind) -> str | None:
    return db.scalar(select(MessageHelp.text).where(MessageHelp.message_id == message_id, MessageHelp.kind == kind))


def stored_help(db: Session, user_id: int, message_id: int, kind: HelpKind) -> LineHelp | None:
    """The help given before for this line, if any. Checks the line belongs to the player."""
    own_line(db, user_id, message_id)
    text = _stored(db, message_id, kind)
    return LineHelp("ok", message_id, kind, text) if text is not None else None


def helps_for(db: Session, message_ids: list[int]) -> dict[int, dict[HelpKind, str]]:
    """Every help already given for these lines, for the conversation history."""
    if not message_ids:
        return {}
    found: dict[int, dict[HelpKind, str]] = {}
    for help_row in db.scalars(select(MessageHelp).where(MessageHelp.message_id.in_(message_ids))):
        found.setdefault(help_row.message_id, {})[HelpKind(help_row.kind)] = help_row.text
    return found


def create_help(db: Session, user_id: int, message_id: int, kind: HelpKind, client: AiClient | None) -> LineHelp:
    """Ask the AI for help with one of the player's NPC lines and store the answer."""
    line = own_line(db, user_id, message_id)
    text, npc, level = line.message.text, line.npc, line.level
    # Read-only so far: no connection is held while the AI answers
    db.rollback()
    deadline = time.monotonic() + get_settings().ai_message_budget_seconds
    result = ask_for_help(client, kind, text, npc, level, deadline=deadline)
    if result.text is None:
        return LineHelp("ai_unavailable", message_id, kind, ai_reason=result.reason)

    db.add(MessageHelp(message_id=message_id, kind=kind, text=result.text))
    try:
        db.commit()
    except IntegrityError:
        # The line was deleted meanwhile (a reset), or a second request stored its help first
        db.rollback()
        earlier = _stored(db, message_id, kind)
        if earlier is None:
            raise HelpNotFoundError from None
        return LineHelp("ok", message_id, kind, earlier)
    return LineHelp("ok", message_id, kind, result.text)
