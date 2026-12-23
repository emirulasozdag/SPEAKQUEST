from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.engines.categories import SkillCategory
from app.engines.free_chat import MAX_CHAT_MESSAGES
from app.models.free_chat import FreeChat, FreeChatStatus
from app.schemas.dialogue import CorrectionOut, DialogueMessageOut
from app.schemas.request import RequestBody


class ChatPartnerOut(BaseModel):
    npc_slug: str
    name: str
    role: str
    location_name: str
    # The open chat with this NPC, if the player is in one
    open_chat_id: int | None


class ChatOptionsOut(BaseModel):
    """Who the player can chat with (#139): the NPCs of the quests they completed."""

    partners: list[ChatPartnerOut]
    # The skill the Learning Engine suggests (choose_practice_focus); the player can pick another
    suggested_topic: SkillCategory
    # No chat can start while a quest is active
    quest_active: bool
    max_messages: int = MAX_CHAT_MESSAGES


class StartChatRequest(RequestBody):
    npc_slug: str
    # null: the suggested topic
    topic: SkillCategory | None = None


class ChatOut(BaseModel):
    id: int
    npc_slug: str
    npc_name: str
    topic: SkillCategory
    status: FreeChatStatus
    player_messages: int
    max_messages: int = MAX_CHAT_MESSAGES
    started_at: datetime
    finished_at: datetime | None

    @classmethod
    def of(cls, chat: FreeChat) -> "ChatOut":
        return cls(
            id=chat.id,
            npc_slug=chat.npc.slug,
            npc_name=chat.npc.name,
            topic=chat.topic,
            status=chat.status,
            player_messages=chat.player_messages,
            started_at=chat.started_at,
            finished_at=chat.finished_at,
        )


class ChatsOut(BaseModel):
    # Newest first
    chats: list[ChatOut]


class ChatSummaryOut(BaseModel):
    """What the chat showed, like a quest's summary; built only from stored messages and mistakes."""

    messages_sent: int
    understood: int
    mistakes: int
    top_category: SkillCategory | None
    examples: list[CorrectionOut]


class ChatDetailOut(BaseModel):
    chat: ChatOut
    # Oldest first, with corrections and help, as in a quest's history
    messages: list[DialogueMessageOut]
    summary: ChatSummaryOut


class ChatTurnOut(BaseModel):
    """One player message in a chat: like a quest's turn, without goals, story or badges."""

    status: Literal["ok", "ai_unavailable"]
    ai_problem: Literal["temporary", "setup"] | None = None
    # The chat after this message: "finished" when the NPC's reply was the goodbye
    chat: ChatOut
    npc_reply: str
    communication_success: bool | None = None
    corrections: list[CorrectionOut] = []
    feedback: str = ""
    correctly_used: list[SkillCategory] = []
    player_message: DialogueMessageOut | None = None
    npc_message: DialogueMessageOut | None = None
