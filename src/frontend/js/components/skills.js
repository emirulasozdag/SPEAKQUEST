// Names for the five skill categories and their states: the only place a page takes them from.
// They match SKILL_LABELS in the backend (engines/categories.py); tests/test_skill_names.py checks it.

export const SKILLS = [
  { id: "present_simple", label: "Present Simple" },
  { id: "past_simple", label: "Past Simple" },
  { id: "question_formation", label: "Question Formation" },
  { id: "prepositions", label: "Prepositions" },
  { id: "vocabulary_usage", label: "Vocabulary Usage" },
];

export const STATUS_LABELS = {
  not_practised: "Not practised yet",
  weak: "Needs practice",
  developing: "Getting there",
  strong: "Strong",
};

export function skillLabel(category) {
  return SKILLS.find((skill) => skill.id === category)?.label ?? category;
}

// A score to show: earned in conversation, or the starting score from the level test (#120)
export function hasScore(skill) {
  return skill.opportunities > 0 || Boolean(skill.from_level_test);
}

export function statusText(skill) {
  if (!skill.opportunities && skill.from_level_test) return "Starting score from your level test";
  return STATUS_LABELS[skill.status] ?? skill.status;
}

// "0–49" for a band of GET /learning/skills
export function bandRange(band) {
  return `${band.lowest}–${band.highest}`;
}
