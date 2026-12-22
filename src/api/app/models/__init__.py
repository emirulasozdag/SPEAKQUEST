"""SQLAlchemy models.

Each table from the data model (users, player_profiles, quests, ...) gets its own module here
and must be imported below, so Alembic can detect it when generating migrations.
"""

from app.core.database import Base
from app.models.badge import PlayerBadge
from app.models.content import Location, Npc, QuestTemplate
from app.models.dialogue import DialogueMessage, MessageHelp
from app.models.exercise import ExerciseAnswer, ExerciseRound
from app.models.free_chat import FreeChat
from app.models.learning import LanguageError, PlacementSkill, ReviewCard, SkillObservation
from app.models.player import PlayerProfile
from app.models.quest_progress import QuestProgress
from app.models.reading import ReadingAnswer
from app.models.story import NpcRelationship, StoryDecision, StoryState
from app.models.user import User

__all__ = [
    "Base",
    "DialogueMessage",
    "ExerciseAnswer",
    "ExerciseRound",
    "FreeChat",
    "MessageHelp",
    "LanguageError",
    "Location",
    "Npc",
    "NpcRelationship",
    "PlacementSkill",
    "PlayerBadge",
    "PlayerProfile",
    "QuestProgress",
    "QuestTemplate",
    "ReadingAnswer",
    "ReviewCard",
    "SkillObservation",
    "StoryDecision",
    "StoryState",
    "User",
]
