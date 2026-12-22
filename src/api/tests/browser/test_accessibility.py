"""Browser checks for the accessibility fixes of #107: what a screen reader user gets on the
character form, the city map and the register form.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.browser.game import PASSWORD, log_in

pytestmark = pytest.mark.browser

EMAIL = "player@example.com"
AVATARS = (
    "Avatar 1: short fair hair and a navy top",
    "Avatar 2: shoulder-length dark hair and an orange top",
    "Avatar 3: short dark grey hair and a green top",
)


@pytest.mark.parametrize("has_character", [False, True], ids=["character form", "profile"])
def test_every_avatar_is_named_by_what_it_shows(page: Page, console, game_api, has_character):
    if has_character:
        game_api.register_with_character()
    else:
        game_api.register()
    log_in(page, EMAIL)
    landing = "dashboard" if has_character else "character"
    expect(page).to_have_url(re.compile(rf"/pages/{landing}\.html$"))

    if has_character:
        page.get_by_role("link", name="Profile").click()

    for name in AVATARS:
        expect(page.get_by_role("radio", name=name, exact=True)).to_have_count(1)
    assert console.errors == []


def test_the_places_next_to_the_map_are_named_buttons_without_headings_inside(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.goto("/pages/map.html")

    # The new player's suggested quest is at Linden House, and the button says so (#119)
    place = page.get_by_role("button", name=re.compile(r"^Linden House Alex · 1 quest open · Suggested for you$"))
    expect(place).to_be_visible()
    expect(page.locator(".sq-place-button")).to_have_count(4)
    # Only phrasing content in a button: no heading or paragraph inside
    expect(page.locator(".sq-place-button :is(h1, h2, h3, h4, h5, h6, p, div)")).to_have_count(0)
    # The place still opens with the keyboard
    place.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("button", name="Start quest")).to_be_visible()
    assert console.errors == []


def test_a_bad_email_gets_one_plain_sentence(page: Page, console):
    page.goto("/pages/register.html")
    page.get_by_label("Email").fill("player@example.test")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Repeat password").fill(PASSWORD)

    page.get_by_role("button", name="Create account").click()

    expect(page.get_by_text("Enter a valid email address.")).to_be_visible()
    expect(page.get_by_text("special-use or reserved name")).to_have_count(0)
    assert console.errors == []


# The contrast of an element's edge with the white inside it (WCAG 2.1, relative luminance)
EDGE_CONTRAST = """element => {
  const luminance = (colour) => {
    const [r, g, b] = colour.match(/[\\d.]+/g).slice(0, 3).map((part) => {
      const value = part / 255;
      return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const style = getComputedStyle(element);
  const [light, dark] = [style.backgroundColor, style.borderTopColor].map(luminance).sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}"""


def test_an_empty_option_can_be_seen(page: Page, console, game_api):
    game_api.register_with_character()
    log_in(page, EMAIL)
    expect(page).to_have_url(re.compile(r"/pages/dashboard\.html$"))

    page.goto("/pages/placement.html?from=profile")

    option = page.get_by_role("radio").first
    expect(option).not_to_be_checked()
    # A control's edge needs 3:1 (WCAG 1.4.11)
    assert option.evaluate(EDGE_CONTRAST) >= 3
    assert console.errors == []


def test_a_focused_field_keeps_its_colours_and_gets_the_ring(page: Page, console):
    page.goto("/pages/login.html")
    email = page.get_by_label("Email")
    white = "rgb(255, 255, 255)"
    expect(email).to_have_css("background-color", white)

    email.click()
    page.keyboard.type("player@example.com")

    # What the player types stays readable: the field once took the ink of the text (#184)
    expect(email).to_be_focused()
    expect(email).to_have_css("background-color", white)
    expect(email).to_have_css("outline-style", "solid")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    button = page.get_by_role("button", name="Log in")
    expect(button).to_be_focused()
    expect(button).to_have_css("outline-style", "solid")
    assert console.errors == []
