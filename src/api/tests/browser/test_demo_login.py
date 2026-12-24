"""The demo players on the login page (services/demo.py): one click opens the game as them."""

import pytest
from playwright.sync_api import Page, expect

from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.routers import demo as demo_router
from app.services.demo import seed_demo_players

pytestmark = pytest.mark.browser


def seed_demo() -> None:
    db_generator = app.dependency_overrides[get_db]()
    seed_demo_players(next(db_generator))
    db_generator.close()


def test_without_demo_mode_the_login_page_shows_no_demo_players(page: Page, console, base_url, monkeypatch):
    # Set here, not read from .env: a developer's .env may have DEMO_MODE=true
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=False))
    seed_demo()
    page.goto(f"{base_url}/pages/login.html")
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    expect(page.get_by_role("heading", name="Demo players")).to_be_hidden()


def test_one_click_opens_the_game_as_the_finished_demo_player(page: Page, console, base_url, monkeypatch):
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=True))
    seed_demo()

    page.goto(f"{base_url}/pages/login.html")
    expect(page.get_by_role("heading", name="Demo players")).to_be_visible()
    expect(page.get_by_role("button", name="Elif · New player")).to_be_visible()
    page.get_by_role("button", name="Burak · Story finished").click()

    expect(page).to_have_url(f"{base_url}/pages/dashboard.html")
    expect(page.get_by_role("heading", name="Good to see you, Burak")).to_be_visible()
    expect(page.get_by_text("Your story has ended")).to_be_visible()


def test_logging_out_as_a_demo_player_goes_back_to_the_demo_players(page: Page, console, base_url, monkeypatch):
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=True))
    seed_demo()

    page.goto(f"{base_url}/pages/login.html")
    # Twice: the next demo player can be opened right away
    for button, name in (("Burak · Story finished", "Burak"), ("Ayşe · Halfway through", "Ayşe")):
        page.get_by_role("button", name=button).click()
        expect(page.get_by_role("heading", name=f"Good to see you, {name}")).to_be_visible()
        page.get_by_role("button", name="Log out").click()
        expect(page).to_have_url(f"{base_url}/pages/login.html")
        expect(page.get_by_role("heading", name="Demo players")).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("path", ["/", "/pages/register.html"])
def test_the_other_visitor_pages_open_the_demo_players_too(page: Page, console, base_url, monkeypatch, path):
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=True))
    seed_demo()

    page.goto(f"{base_url}{path}")
    expect(page.get_by_role("heading", name="Demo players")).to_be_visible()
    page.get_by_role("button", name="Ayşe · Halfway through").click()

    expect(page.get_by_role("heading", name="Good to see you, Ayşe")).to_be_visible()
    assert console.errors == []


@pytest.mark.parametrize("path", ["/", "/pages/register.html"])
def test_without_demo_mode_the_other_visitor_pages_show_none(page: Page, console, base_url, monkeypatch, path):
    monkeypatch.setattr(demo_router, "get_settings", lambda: Settings(demo_mode=False))
    seed_demo()
    with page.expect_response("**/api/demo/accounts") as answer:
        page.goto(f"{base_url}{path}")
    assert answer.value.status == 404
    expect(page.locator("#demo-players")).to_be_hidden()
    assert console.errors == []
