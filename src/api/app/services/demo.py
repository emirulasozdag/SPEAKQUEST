"""Demo players for the presentation: three accounts at three points of the story.

A new player sees one open place on the map, so the rest of the game cannot be shown in a few
minutes. seed_demo_players() builds these accounts by playing the game through the same services a
real player uses (start, send a message, decide, complete): XP, levels, skill scores, trust, badges,
unlocked quests and the ending are all worked out by the engines. Only the NPC's analysis is written
in advance (ScriptedAi), so seeding makes no AI call and gives the same result every time.

The players follow docs/demo.md: Ayşe makes Past Simple mistakes, Burak makes Question Formation
mistakes. They log in from the login page with one click, but only while DEMO_MODE is on
(routers/demo.py); their passwords are random and never shown.
"""

import json
import secrets
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.schema import load_content
from app.core.config import Settings
from app.engines.categories import SkillCategory
from app.models.content import QuestTemplate
from app.models.player import EnglishLevel, LearningGoal
from app.models.user import User
from app.schemas.player import ProfileUpdateRequest
from app.services import dialogue as dialogue_service
from app.services import quests as quest_service
from app.services import story as story_service
from app.services.players import save_profile
from app.services.users import create_user, remove_account


@dataclass(frozen=True)
class Mistake:
    category: SkillCategory
    original: str
    corrected: str
    # Turkish: demo mistakes are stored with the default explanation language, tr (#133)
    explanation: str


@dataclass(frozen=True)
class Turn:
    """One player message and the NPC's answer to it."""

    text: str
    npc_reply: str
    mistakes: tuple[Mistake, ...] = ()
    correctly_used: tuple[SkillCategory, ...] = ()


@dataclass(frozen=True)
class QuestPlay:
    slug: str
    turns: tuple[Turn, ...]
    # (decision id, option id) from the quest file, made after the conversation
    decision: tuple[str, str] | None = None
    # False leaves the quest active, as if the player stopped in the middle
    complete: bool = True


@dataclass(frozen=True)
class DemoPlayer:
    slug: str
    email: str
    label: str
    description: str
    character: ProfileUpdateRequest
    quests: tuple[QuestPlay, ...] = field(default=())


PS = SkillCategory.PRESENT_SIMPLE
PAST = SkillCategory.PAST_SIMPLE
QF = SkillCategory.QUESTION_FORMATION
PREP = SkillCategory.PREPOSITIONS
VOCAB = SkillCategory.VOCABULARY_USAGE

PAST_TR = "Geçmişte bitmiş bir eylemden bahsederken fiilin ikinci hali (Past Simple) kullanılır."
QF_TR = "Soru cümlesinde yardımcı fiil (do/does/did) özneden önce gelir."

ELIF = DemoPlayer(
    slug="new",
    email="demo.new@example.com",
    label="New player",
    description="Elif has just arrived in London: one place is open on the map.",
    character=ProfileUpdateRequest(
        character_name="Elif", avatar=1, english_level=EnglishLevel.B1, learning_goal=LearningGoal.EVERYDAY
    ),
)

AYSE = DemoPlayer(
    slug="midway",
    email="demo.midway@example.com",
    label="Halfway through",
    description="Ayşe has finished three quests and is in the middle of the fourth. Past Simple is her weak spot.",
    character=ProfileUpdateRequest(
        character_name="Ayşe", avatar=2, english_level=EnglishLevel.B1, learning_goal=LearningGoal.EVERYDAY
    ),
    quests=(
        QuestPlay(
            "meet_your_neighbor",
            (
                Turn(
                    "Hi Alex! Nice to meet you. I'm Ayşe and I am from Izmir, in Turkey.",
                    "Lovely to meet you, Ayşe! Izmir, by the sea? When did you get to London?",
                    correctly_used=(PS,),
                ),
                Turn(
                    "Yesterday I arrive in the city and I sleep very late. Every morning I usually go running in the park.",
                    "Running every morning, brilliant! Burgess Park is just round the corner.",
                    mistakes=(
                        Mistake(PAST, "Yesterday I arrive in the city", "Yesterday I arrived in the city", PAST_TR),
                        Mistake(PAST, "I sleep very late", "I slept very late", PAST_TR),
                    ),
                    correctly_used=(PS,),
                ),
            ),
            decision=("help_alex_move", "help"),
        ),
        QuestPlay(
            "morning_at_the_cafe",
            (
                Turn(
                    "Good morning, Mia! Can I have a flat white and a croissant, please?",
                    "Morning! Coming right up. Do you like it strong?",
                    correctly_used=(VOCAB,),
                ),
                Turn(
                    "Yes, strong please. I live in the building next to the café, on the second floor.",
                    "Oh, you're Alex's new neighbour! Here you go, enjoy.",
                    correctly_used=(PREP, VOCAB),
                ),
            ),
            decision=("watch_mia_bag", "watch"),
        ),
        QuestPlay(
            "the_job_interview",
            (
                Turn(
                    "Good afternoon, Olivia. I'm Ayşe. Last year I work in a hotel in Izmir.",
                    "Welcome, Ayşe. A hotel, that's useful for us. What did you do there?",
                    mistakes=(Mistake(PAST, "Last year I work in a hotel", "Last year I worked in a hotel", PAST_TR),),
                ),
                Turn(
                    "I helped tourists with their trips and I booked tickets for them. I want this job because I love travel.",
                    "That sounds like exactly what we do here. I'm impressed.",
                    correctly_used=(PAST,),
                ),
            ),
        ),
        QuestPlay(
            "a_walk_to_the_market",
            (
                Turn(
                    "Hello Rosa! Where can I find a lamp for my new flat?",
                    "Hello, love! The lamp stall is behind the fruit stalls. What else do you need?",
                    correctly_used=(QF,),
                ),
            ),
            complete=False,
        ),
    ),
)

BURAK = DemoPlayer(
    slug="finished",
    email="demo.finished@example.com",
    label="Story finished",
    description="Burak has played every quest and helped everyone along the way: his story has its happiest ending.",
    character=ProfileUpdateRequest(
        character_name="Burak", avatar=3, english_level=EnglishLevel.B1, learning_goal=LearningGoal.EVERYDAY
    ),
    quests=(
        QuestPlay(
            "meet_your_neighbor",
            (
                Turn(
                    "Hello Alex! My name is Burak and I come from Ankara.",
                    "Nice to meet you, Burak! Ankara, the capital. What do you do there?",
                    correctly_used=(PS,),
                ),
                Turn(
                    "Where you work? I usually work from home every day.",
                    "I work at the bike shop on the high street. Working from home sounds nice!",
                    mistakes=(Mistake(QF, "Where you work?", "Where do you work?", QF_TR),),
                    correctly_used=(PS,),
                ),
            ),
            decision=("help_alex_move", "help"),
        ),
        QuestPlay(
            "the_job_interview",
            (
                Turn(
                    "Good morning, Olivia. I worked at a travel agency in Ankara for two years.",
                    "Two years, very good. Why do you want to work at Bright Path?",
                    correctly_used=(PAST,),
                ),
                Turn(
                    "I want this job because I love helping people. What I do on my first day?",
                    "You'll meet the team and learn our booking system. Welcome aboard!",
                    mistakes=(Mistake(QF, "What I do on my first day?", "What do I do on my first day?", QF_TR),),
                ),
            ),
        ),
        QuestPlay(
            "morning_at_the_cafe",
            (
                Turn(
                    "Hi Mia, a tea with milk and a bacon sandwich, please.",
                    "Proper British breakfast! Anything else?",
                    correctly_used=(VOCAB,),
                ),
                Turn(
                    "No, thanks. I live upstairs, next to Alex. You have cinnamon rolls?",
                    "Fresh this morning! I'll put one aside for you.",
                    mistakes=(Mistake(QF, "You have cinnamon rolls?", "Do you have cinnamon rolls?", QF_TR),),
                    correctly_used=(PREP,),
                ),
            ),
            decision=("watch_mia_bag", "watch"),
        ),
        QuestPlay(
            "a_walk_to_the_market",
            (
                Turn(
                    "Hello Rosa! Where is the stall with the plants?",
                    "Just opposite the bridge, next to the bakery van.",
                    correctly_used=(QF, PREP),
                ),
                Turn(
                    "Thanks! I'll buy a small plant for my window because my flat is very grey.",
                    "Good choice. A bit of green makes any flat a home.",
                    correctly_used=(VOCAB,),
                ),
            ),
            decision=("festival_volunteer", "volunteer"),
        ),
        QuestPlay(
            "first_day_at_work",
            (
                Turn(
                    "Every morning I open the office at nine and I check the emails.",
                    "Perfect routine. Now, a customer is waiting at the desk.",
                    correctly_used=(PS,),
                ),
                Turn(
                    "Good afternoon! I can book a train ticket to Edinburgh for you. When do you want to travel?",
                    "The customer looks relieved. Well done, Burak.",
                    correctly_used=(QF, VOCAB),
                ),
            ),
            decision=("late_customer", "stay_and_help"),
        ),
        QuestPlay(
            "the_house_meeting",
            (
                Turn(
                    "I usually leave home at eight and I take the bus to London Bridge.",
                    "Early bird! So the washing machine is free for you in the evenings?",
                    correctly_used=(PS,),
                ),
                Turn(
                    "Yes, I always do my washing on Sunday. We put the bins out on Wednesday evening, right?",
                    "Exactly, bin day is Thursday. Let's write that on the house rules.",
                    correctly_used=(PS, QF),
                ),
            ),
        ),
        QuestPlay(
            "a_weekend_away",
            (
                Turn(
                    "When does your sister want to travel? And how many people are going?",
                    "On her birthday weekend, the 14th. Just Grace and her partner Tom.",
                    correctly_used=(QF,),
                ),
                Turn(
                    "How much you want to spend? Does she like the sea?",
                    "About four hundred pounds, and yes, she loves the seaside!",
                    mistakes=(Mistake(QF, "How much you want to spend?", "How much do you want to spend?", QF_TR),),
                    correctly_used=(QF,),
                ),
                Turn(
                    "Then I suggest a weekend in Brighton. The train takes one hour and there is a nice B&B.",
                    "Brighton is perfect. Grace will love it, thank you!",
                    correctly_used=(PS, VOCAB),
                ),
            ),
        ),
        QuestPlay(
            "the_flat_viewing",
            (
                Turn(
                    "How much is the rent for the bigger flat?",
                    "Thirteen hundred and fifty pounds a month, and the bills are extra.",
                    correctly_used=(QF,),
                ),
                Turn(
                    "Does it have a washing machine? I need a quiet room because I work from home.",
                    "There's a shared one in the basement. And the back room is very quiet. It faces the garden.",
                    correctly_used=(QF, PS),
                ),
            ),
        ),
        QuestPlay(
            "the_missing_backpack",
            (
                Turn(
                    "Yesterday I saw a man in a red jacket near the counter.",
                    "A red jacket? That's a real clue. What else did you notice?",
                    correctly_used=(PAST,),
                ),
                Turn(
                    "Did he leave with a bag? Maybe we can ask the shop next door about their camera.",
                    "Great idea. Let's go and ask them now.",
                    correctly_used=(QF, PAST),
                ),
            ),
        ),
        QuestPlay(
            "the_river_festival",
            (
                Turn(
                    "Let's put the roses at the front and the small plants on the table behind them.",
                    "Lovely, the stall looks beautiful already.",
                    correctly_used=(PREP,),
                ),
                Turn(
                    "Welcome to the festival! The music stage is next to the bridge and the food stalls are behind us.",
                    "The visitors are smiling. You're a natural, Burak!",
                    correctly_used=(PREP, VOCAB),
                ),
            ),
            decision=("invite_neighbours", "invite"),
        ),
    ),
)

DEMO_PLAYERS: tuple[DemoPlayer, ...] = (ELIF, AYSE, BURAK)


def demo_enabled(settings: Settings) -> bool:
    """Demo logins exist only where DEMO_MODE is on, and never in production."""
    return settings.demo_mode and settings.environment.lower() != "production"


def find_demo_player(slug: str) -> DemoPlayer | None:
    return next((player for player in DEMO_PLAYERS if player.slug == slug), None)


class ScriptedAi:
    """Answers each message with the next written-in-advance analysis. Only the demo seed uses it:
    the running game always asks the real AI."""

    def __init__(self) -> None:
        self._replies: list[str] = []

    def queue(self, reply: dict) -> None:
        self._replies.append(json.dumps(reply))

    def complete(self, system: str, user: str, deadline: float | None = None) -> str:
        if not self._replies:
            raise RuntimeError("ScriptedAi has no reply left for this message")
        return self._replies.pop(0)


def _analysis(turn: Turn, objectives_met: list[str]) -> dict:
    return {
        "npc_reply": turn.npc_reply,
        "communication_success": True,
        "detected_errors": [
            {"category": m.category.value, "original": m.original, "corrected": m.corrected, "explanation": m.explanation}
            for m in turn.mistakes
        ],
        "correctly_used": [category.value for category in turn.correctly_used],
        "feedback": "Well done!" if not turn.mistakes else "Good, just watch the verb form.",
        "suggested_story_action": "continue",
        "objectives_met": objectives_met,
    }


def _objectives(slug: str) -> list[str]:
    quest = next(quest for quest in load_content().quests if quest.slug == slug)
    return [objective.id for objective in quest.objectives]


def _play(db: Session, user_id: int, play: QuestPlay, ai: ScriptedAi) -> None:
    quest = db.scalar(select(QuestTemplate).where(QuestTemplate.slug == play.slug))
    if quest is None:
        raise ValueError(f"demo quest {play.slug!r} is not in the database; run the content seed first")
    quest_service.start_quest(db, user_id, quest.id)
    goals = _objectives(play.slug)
    for number, turn in enumerate(play.turns, start=1):
        # The goals tick off as the conversation goes on; a finished quest has them all by the end
        if play.complete:
            share = len(goals) if number == len(play.turns) else max(1, len(goals) * number // len(play.turns) - 1)
        else:
            share = min(1, len(goals))
        ai.queue(_analysis(turn, goals[:share]))
        dialogue_service.send_message(db, user_id, turn.text, ai)
    if play.decision:
        story_service.make_decision(db, user_id, quest.id, *play.decision)
    if play.complete:
        quest_service.complete_quest(db, user_id, quest.id)


def seed_demo_player(db: Session, player: DemoPlayer) -> User:
    """Creates the player from scratch; an older copy of the account is removed first."""
    old = db.scalar(select(User).where(User.email == player.email))
    if old is not None:
        remove_account(db, old)
    # Nobody types this password: demo players log in from the login page in demo mode
    user = create_user(db, email=player.email, password=secrets.token_urlsafe(24))
    save_profile(db, user.id, player.character)
    ai = ScriptedAi()
    for play in player.quests:
        _play(db, user.id, play, ai)
    return user


def seed_demo_players(db: Session) -> list[User]:
    return [seed_demo_player(db, player) for player in DEMO_PLAYERS]


def add_missing_demo_players(db: Session) -> list[DemoPlayer]:
    """Creates only the demo players that are not there yet; the others keep what was played in them.

    Runs at every start in demo mode (docker-compose.yml). Seeding commits quest by quest, so when it
    fails the half-played account is removed: the next start would take it for a finished one.
    """
    emails = [player.email for player in DEMO_PLAYERS]
    existing = set(db.scalars(select(User.email).where(User.email.in_(emails))))
    missing = [player for player in DEMO_PLAYERS if player.email not in existing]
    for player in missing:
        try:
            seed_demo_player(db, player)
        except Exception:
            db.rollback()
            unfinished = db.scalar(select(User).where(User.email == player.email))
            if unfinished is not None:
                remove_account(db, unfinished)
            raise
    return missing
