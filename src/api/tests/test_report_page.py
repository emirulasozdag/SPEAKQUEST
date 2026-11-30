"""#98: the printable learning report page, its script and its print styles."""

import re

from app.content.schema import CONTENT_DIR

FRONTEND = CONTENT_DIR.parents[2] / "frontend"


def read(*parts: str) -> str:
    return FRONTEND.joinpath(*parts).read_text(encoding="utf-8")


def test_the_report_page_needs_a_login_and_has_a_title_and_description():
    html = read("pages", "report.html")

    assert '<body data-auth="required">' in html
    assert "<title>Learning report – SpeakQuest</title>" in html
    assert re.search(r'<meta name="description" content="[^"]{20,}"', html)
    assert 'src="/js/pages/report.js"' in html


def test_the_report_page_is_served(client):
    assert client.get("/pages/report.html").status_code == 200


def test_the_skills_table_has_a_caption_and_column_headers():
    html = read("pages", "report.html")

    assert "<caption>" in html
    assert html.count('<th scope="col">') == 3


def test_the_page_has_no_inline_style_or_script():
    html = read("pages", "report.html")

    assert "<style" not in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)
    assert "style=" not in html


def test_the_page_script_uses_the_api_and_prints_without_innerhtml():
    script = read("js", "pages", "report.js")

    assert "innerHTML" not in script
    assert "window.print()" in script
    for call in ("getSkills(", "getLearningErrors(", "getRecommendations(", "getQuests(", "getProgress(", "getProfile("):
        assert call in script


def test_the_report_helpers_do_not_touch_the_dom():
    helpers = read("js", "components", "report.js")

    assert "document." not in helpers
    assert "innerHTML" not in helpers


def test_the_report_has_a_print_button_and_a_way_back_that_are_not_printed():
    html = read("pages", "report.html")

    assert 'id="print-button"' in html
    assert re.search(r'class="sq-no-print[^"]*"[^>]*>\s*<button id="print-button"', html)
    assert 'href="/pages/progress.html">Back to progress' in html


def test_the_stylesheet_has_print_rules():
    css = read("css", "main.css")
    print_block = css[css.index("@media print") :]

    assert ".sq-no-print" in print_block
    assert "break-inside: avoid" in print_block
    assert "box-shadow: none" in print_block


def test_the_progress_page_links_to_the_report():
    assert 'href="/pages/report.html"' in read("pages", "progress.html")
