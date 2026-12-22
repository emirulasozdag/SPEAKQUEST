"""Demo players for the presentation: the seed plays the real game, the logins exist only in demo mode."""

from contextlib import nullcontext

import pytest
from sqlalchemy import func, select

from app.content.seed import seed_content
from app.core.config import Settings
from app.models.user import User
from app.routers import demo as demo_router
from app.services import demo
from app.services import learning as learning_service
from app.services import quests as quest_service
from app.services.players import get_profile
from app.services.story import reached_ending
from app.services.quests import QuestStatus
from app.services.users import remove_account
from scripts import seed_demo_players as seed_script
from tests.repo_files import repo_file


@pytest.fixture
def seeded(db_session):
    seed_content(db_session)
    demo.seed_demo_players(db_session)
    return db_session


def user(db, player: demo.DemoPlayer) -> User:
    return db.scalar(select(User).where(User.email == player.email))


def statuses(db, player: demo.DemoPlayer) -> dict[str, QuestStatus]:
    return {item.quest.slug: item.status for item in quest_service.list_player_quests(db, user(db, player).id)}


def test_the_new_player_has_a_character_and_nothing_played(seeded):
    profile = get_profile(seeded, user(seeded, demo.ELIF).id)
    assert (profile.character_name, profile.level, profile.xp) == ("Elif", 1, 0)
    played = [status for status in statuses(seeded, demo.ELIF).values() if status != QuestStatus.LOCKED]
    assert played == [QuestStatus.AVAILABLE]


def test_the_player_halfway_has_most_of_the_map_open_and_one_quest_going(seeded):
    by_slug = statuses(seeded, demo.AYSE)
    done = {slug for slug, status in by_slug.items() if status == QuestStatus.COMPLETED}
    assert done == {"meet_your_neighbor", "morning_at_the_cafe", "the_job_interview"}
    assert by_slug["a_walk_to_the_market"] == QuestStatus.ACTIVE
    # Her decisions opened the follow-up quests of the neighbour and the café
    assert by_slug["the_flat_viewing"] == QuestStatus.AVAILABLE
    assert by_slug["the_missing_backpack"] == QuestStatus.AVAILABLE
    # Past Simple is her weak spot, as in docs/demo.md
    skills = learning_service.get_skill_scores(seeded, user(seeded, demo.AYSE).id)
    assert skills["past_simple"].error_count == 2


def test_the_finished_player_reached_an_ending_with_every_quest_done(seeded):
    assert set(statuses(seeded, demo.BURAK).values()) == {QuestStatus.COMPLETED}
    assert reached_ending(seeded, user(seeded, demo.BURAK).id) is not None
    profile = get_profile(seeded, user(seeded, demo.BURAK).id)
    assert profile.xp == 880


def test_seeding_again_starts_the_demo_players_over(seeded):
    demo.seed_demo_players(seeded)
    emails = [player.email for player in demo.DEMO_PLAYERS]
    assert seeded.scalar(select(func.count()).select_from(User).where(User.email.in_(emails))) == 3
    assert get_profile(seeded, user(seeded, demo.BURAK).id).xp == 880


# --- at every start (--missing-only) --------------------------------------------------------------


@pytest.fixture
def start(db_session, monkeypatch):
    """start(on, environment): what docker-compose.yml runs before the API, on the test database."""
    seed_content(db_session)
    monkeypatch.setattr(seed_script, "SessionLocal", lambda: nullcontext(db_session))

    def run(on: bool = True, environment: str = "development") -> None:
        settings = Settings(demo_mode=on, environment=environment)
        monkeypatch.setattr(seed_script, "get_settings", lambda: settings)
        seed_script.main(["--missing-only"])

    return run


def test_a_start_in_demo_mode_creates_the_players(db_session, start, capsys):
    start()
    assert get_profile(db_session, user(db_session, demo.BURAK).id).xp == 880
    assert "Demo players added: Elif, Ayşe, Burak" in capsys.readouterr().out


def test_the_next_start_keeps_them_as_they_are(db_session, start, capsys):
    start()
    before = {player.slug: user(db_session, player).id for player in demo.DEMO_PLAYERS}
    capsys.readouterr()

    start()

    assert {player.slug: user(db_session, player).id for player in demo.DEMO_PLAYERS} == before
    assert "already there" in capsys.readouterr().out


def test_only_a_deleted_player_comes_back(db_session, start):
    start()
    burak = user(db_session, demo.BURAK).id
    remove_account(db_session, user(db_session, demo.ELIF))

    start()

    assert user(db_session, demo.ELIF) is not None
    assert user(db_session, demo.BURAK).id == burak


@pytest.mark.parametrize("settings", [{"on": False}, {"environment": "production"}])
def test_without_demo_mode_a_start_creates_nobody(db_session, start, settings):
    start(**settings)
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


def test_a_player_that_failed_halfway_is_not_left_behind(db_session, start, monkeypatch):
    def fail(*args):
        raise RuntimeError("stopped halfway")

    with monkeypatch.context() as broken:
        # Ayşe is the first with a decision; her first conversation is already stored by then
        broken.setattr(demo.story_service, "make_decision", fail)
        with pytest.raises(RuntimeError):
            start()
    assert user(db_session, demo.ELIF) is not None
    assert user(db_session, demo.AYSE) is None

    start()
    assert statuses(db_session, demo.AYSE)["a_walk_to_the_market"] == QuestStatus.ACTIVE


def test_the_compose_file_runs_it_before_the_api():
    command = repo_file("docker-compose.yml").read_text(encoding="utf-8").split("command:")[1]
    assert command.index("alembic upgrade head") < command.index("--missing-only") < command.index("uvicorn")


# --- logins ---------------------------------------------------------------------------------------


@pytest.fixture
def demo_mode(monkeypatch):
    # Set in every test: a developer's .env may have DEMO_MODE=true
    def turn_on(on: bool = True, environment: str = "development") -> None:
        settings = Settings(demo_mode=on, environment=environment)
        monkeypatch.setattr(demo_router, "get_settings", lambda: settings)

    return turn_on


def test_without_demo_mode_the_routes_do_not_exist(client, seeded, demo_mode):
    demo_mode(on=False)
    assert client.get("/api/demo/accounts").status_code == 404
    assert client.post("/api/demo/login", json={"slug": "new"}).status_code == 404


def test_production_never_has_demo_logins(client, seeded, demo_mode):
    demo_mode(environment="production")
    assert client.get("/api/demo/accounts").status_code == 404


def test_demo_mode_lists_the_players_without_emails(client, seeded, demo_mode):
    demo_mode()
    response = client.get("/api/demo/accounts")
    assert response.status_code == 200
    assert [(item["slug"], item["character_name"]) for item in response.json()] == [
        ("new", "Elif"),
        ("midway", "Ayşe"),
        ("finished", "Burak"),
    ]
    assert "@" not in response.text


def test_a_demo_login_is_a_real_session(client, seeded, demo_mode):
    demo_mode()
    token = client.post("/api/demo/login", json={"slug": "finished"}).json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == demo.BURAK.email


def test_before_the_seed_there_is_nobody_to_log_in_as(client, db_session, demo_mode):
    demo_mode()
    assert client.get("/api/demo/accounts").json() == []
    response = client.post("/api/demo/login", json={"slug": "new"})
    assert response.status_code == 404
    assert "seed_demo_players" in response.json()["detail"]
    assert client.post("/api/demo/login", json={"slug": "someone"}).status_code == 404
