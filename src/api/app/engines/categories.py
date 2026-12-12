"""Language skill categories, shared by quest content, the AI response schema and the
Learning Engine. A category added here becomes valid everywhere."""

from collections.abc import Mapping
from enum import StrEnum


class SkillCategory(StrEnum):
    PRESENT_SIMPLE = "present_simple"
    PAST_SIMPLE = "past_simple"
    QUESTION_FORMATION = "question_formation"
    PREPOSITIONS = "prepositions"
    VOCABULARY_USAGE = "vocabulary_usage"


# The one place a skill gets its name for the player (#120). The frontend's copy
# (src/frontend/js/components/skills.js) must match it; tests/test_skill_names.py checks that.
SKILL_LABELS: Mapping[SkillCategory, str] = {
    SkillCategory.PRESENT_SIMPLE: "Present Simple",
    SkillCategory.PAST_SIMPLE: "Past Simple",
    SkillCategory.QUESTION_FORMATION: "Question Formation",
    SkillCategory.PREPOSITIONS: "Prepositions",
    SkillCategory.VOCABULARY_USAGE: "Vocabulary Usage",
}
