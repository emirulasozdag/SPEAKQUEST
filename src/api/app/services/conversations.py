"""Which conversation a message belongs to (#139).

A message belongs to a quest (its quest_progress row) or to a free chat, and through it to one
player. Every query that needs "this player's messages" or "where was this said" asks here, so
both kinds of conversation are always counted the same way.
"""

from sqlalchemy import ColumnElement, Select, case, literal, or_
from sqlalchemy.orm import aliased

from app.models.content import Npc, QuestTemplate
from app.models.dialogue import DialogueMessage
from app.models.free_chat import FreeChat
from app.models.quest_progress import QuestProgress

ChatNpc = aliased(Npc, name="chat_npc")


def owned_messages(select_from: Select) -> Select:
    """The query with both conversation tables joined to DialogueMessage (outer joins: a message
    has only one of them). Use with message_owner() in the WHERE clause."""
    return select_from.outerjoin(QuestProgress, QuestProgress.id == DialogueMessage.quest_progress_id).outerjoin(
        FreeChat, FreeChat.id == DialogueMessage.free_chat_id
    )


def message_owner(user_id: int) -> ColumnElement[bool]:
    """True for a message of this player, in a quest or in a free chat."""
    return or_(QuestProgress.user_id == user_id, FreeChat.user_id == user_id)


def with_place(select_from: Select) -> Select:
    """owned_messages() plus the quest's template and the chat's NPC, for conversation_title()."""
    return (
        owned_messages(select_from)
        .outerjoin(QuestTemplate, QuestTemplate.id == QuestProgress.quest_template_id)
        .outerjoin(ChatNpc, ChatNpc.id == FreeChat.npc_id)
    )


def conversation_title() -> ColumnElement[str]:
    """The quest's title, or "Chat with Alex" for a free chat (with_place() must be joined)."""
    return case(
        (QuestTemplate.id.is_not(None), QuestTemplate.title),
        else_=literal("Chat with ") + ChatNpc.name,
    )
