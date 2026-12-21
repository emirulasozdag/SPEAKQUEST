"""Rules of a free chat (#139): a conversation with no quest, goals, XP, trust or decisions.

Pure functions only; the service (services/free_chat.py) stores what they decide.
"""

from dataclasses import dataclass

from app.engines.categories import SkillCategory

# Player messages in one chat. The NPC's answer to the last one says goodbye and the chat ends
# there, so a chat never goes on forever and always ends kindly.
MAX_CHAT_MESSAGES = 8


@dataclass(frozen=True)
class ChatTurn:
    """What one more player message means for the chat."""

    # The number of player messages after this one
    player_messages: int
    # The NPC's reply to this message ends the chat with a goodbye
    closing: bool


def next_turn(player_messages: int) -> ChatTurn:
    """The chat after one more player message. Raises ValueError for a chat that is already full."""
    if not 0 <= player_messages < MAX_CHAT_MESSAGES:
        raise ValueError(f"a chat holds {MAX_CHAT_MESSAGES} player messages, not {player_messages + 1}")
    count = player_messages + 1
    return ChatTurn(player_messages=count, closing=count == MAX_CHAT_MESSAGES)


def chat_partners(completed_quest_npcs: list[str]) -> list[str]:
    """The NPCs the player can chat with: those of the quests they completed, each once, in the order
    the quests were completed. Someone the player has never finished a quest with is still a stranger."""
    return list(dict.fromkeys(completed_quest_npcs))


def chat_topic(suggested: SkillCategory, chosen: SkillCategory | None) -> SkillCategory:
    """The skill the NPC brings up: the player's own choice, otherwise the suggestion."""
    return chosen if chosen is not None else suggested
