"""One name per skill (#120): the backend's SKILL_LABELS. The frontend is static files, so its copy
in components/skills.js is checked here instead of being served by the API."""

import re

from app.content.schema import CONTENT_DIR
from app.engines.categories import SKILL_LABELS, SkillCategory
from app.engines.learning import PLACEMENT_START_SCORES, PRIOR_SCORE, SkillStatus

FRONTEND = CONTENT_DIR.parents[2] / "frontend"


def read(path: str) -> str:
    return (FRONTEND / path).read_text(encoding="utf-8")


def test_every_skill_has_a_name():
    assert set(SKILL_LABELS) == set(SkillCategory)


def test_the_frontend_uses_the_same_names_in_the_same_order():
    found = re.findall(r'\{ id: "(\w+)", label: "([^"]+)" \}', read("js/components/skills.js"))

    assert found == [(category.value, SKILL_LABELS[category]) for category in SkillCategory]


def test_the_frontend_names_every_status():
    labels = read("js/components/skills.js").split("STATUS_LABELS = {")[1].split("}")[0]

    assert set(re.findall(r"(\w+):", labels)) == {status.value for status in SkillStatus}


def test_no_page_builds_its_own_skill_names():
    for script in (FRONTEND / "js").rglob("*.js"):
        text = script.read_text(encoding="utf-8")
        assert 'replaceAll("_", " ")' not in text, script.name
        if script.name != "skills.js":
            assert not any(f'"{label}"' in text for label in SKILL_LABELS.values()), script.name


def test_explanations_are_marked_with_their_language_and_labelled():
    component = read("js/components/explanation.js")

    assert "note.lang = lang" in component
    assert '"Açıklama: "' in component and '"Explanation: "' in component
    # The conversation lines of the quest dialogue and the free chat are built in one component (#139)
    for page in ("components/conversation", "pages/progress"):
        script = read(f"js/{page}.js")
        explanations = re.findall(r"\w*\(?\w+\.explanation\b", script)
        assert explanations and all(use.startswith("explanationNote(") for use in explanations), page
        # Each note gets the language stored with its own mistake (#133)
        assert re.search(r"explanationNote\([^)]*\.explanation_language\)", script), page


def test_the_progress_page_names_the_real_starting_scores():
    lowest, highest = PLACEMENT_START_SCORES
    text = f"Every skill starts at {PRIOR_SCORE}, or between {lowest} and {highest} if you took the level test."

    assert text in read("pages/progress.html")
