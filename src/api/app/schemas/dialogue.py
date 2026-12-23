from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.engines.categories import SkillCategory
from app.models.dialogue import HelpKind, MessageRole
from app.models.player import ExplanationLanguage
from app.schemas.badges import EarnedBadgeOut
from app.schemas.request import RequestBody


class CorrectionOut(BaseModel):
    category: SkillCategory
    original: str
    corrected: str
    # One short sentence, in the language named by explanation_language (#133)
    explanation: str
    explanation_language: ExplanationLanguage = ExplanationLanguage.TR


class DialogueMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: MessageRole
    text: str
    # Only on player messages; null for the NPC
    communication_success: bool | None
    # The AI's comment and the skills used without a mistake (#120); empty on NPC lines
    feedback: str
    correctly_used: list[SkillCategory]
    # A corrected sentence sent again: not counted in the skill scores
    practice: bool
    # What the player sees under an NPC line, e.g. "Alex smiles." (#123); null when nothing happened
    reaction: str | None
    # Trust that reaction added (0 when nothing changed)
    trust_change: int
    created_at: datetime
    # Only filled when the history is read: the mistakes found in this player message. A turn
    # answer carries its corrections at the top level instead.
    corrections: list["CorrectionOut"] = []
    # Only filled when the history is read: the help already given for this NPC line (#137),
    # by kind ("simpler", "turkish")
    helps: dict[HelpKind, str] = {}


class DialogueSummaryOut(BaseModel):
    """What a quest's conversation showed. Built only from stored messages and mistakes."""

    quest_id: int
    messages_sent: int
    understood: int
    mistakes: int
    # Most frequent mistake category, null when the player made none or two categories tie
    top_category: SkillCategory | None
    # One to three corrections (empty when there were no mistakes)
    examples: list["CorrectionOut"]


class DialogueHistoryOut(BaseModel):
    quest_id: int
    messages: list[DialogueMessageOut]


class SendMessageRequest(RequestBody):
    # Length and emptiness are checked by the service after trimming, so the player gets one
    # clear sentence instead of a validation list
    message: str
    # True when the player sends a corrected sentence again to practise it (#120)
    practice: bool = False


class StoryActionOut(BaseModel):
    """What the AI suggested for the story and whether the Story Engine allowed it."""

    suggested: str
    accepted: bool
    # What the player sees under the NPC's reply, e.g. "Alex smiles." (#123); null when the action
    # was refused or is a plain "continue"
    reaction: str | None = None
    # Trust the action added to the quest's NPC (0 when nothing changed)
    trust_change: int = 0


class ObjectiveStateOut(BaseModel):
    id: str
    description: str
    # Set only by the backend; the AI's claim is checked first (engines/objectives.py)
    met: bool


class DialogueTurnOut(BaseModel):
    # "ai_unavailable": the NPC answered with a fallback line, nothing was saved, try again
    status: Literal["ok", "ai_unavailable"]
    # Only with "ai_unavailable": "temporary" when sending again may work (timeout, busy provider),
    # "setup" when it cannot until the server's AI settings are fixed (no key, key rejected, wrong
    # model). The provider's own reason is not passed on (#105).
    ai_problem: Literal["temporary", "setup"] | None = None
    quest_id: int
    npc_reply: str
    # Whether the NPC understood the player; judged apart from grammar. Null when AI was unavailable.
    communication_success: bool | None = None
    corrections: list[CorrectionOut] = []
    # One short comment by the AI; for a message that was not understood, why and an example answer
    feedback: str = ""
    # Skills used without a mistake in this message (#120)
    correctly_used: list[SkillCategory] = []
    story_action: StoryActionOut | None = None
    # Every objective of the quest with its state after this message (met and still open), and the
    # ids this message fulfilled for the first time. Empty when the AI was unavailable.
    objectives: list[ObjectiveStateOut] = []
    newly_met: list[str] = []
    player_message: DialogueMessageOut | None = None
    npc_message: DialogueMessageOut | None = None
    # Badges this message earned (#93); empty when the AI was unavailable
    badges_earned: list[EarnedBadgeOut] = []


class LineHelpRequest(RequestBody):
    kind: HelpKind


class LineHelpOut(BaseModel):
    """An NPC line said more simply or in Turkish (#137)."""

    # "ai_unavailable": no help this time and nothing stored; the conversation goes on as before
    status: Literal["ok", "ai_unavailable"]
    # Only with "ai_unavailable", as in DialogueTurnOut
    ai_problem: Literal["temporary", "setup"] | None = None
    message_id: int
    kind: HelpKind
    text: str | None = None
