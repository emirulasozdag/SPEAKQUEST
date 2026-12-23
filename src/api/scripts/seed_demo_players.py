"""Create the three demo players for the presentation (app/services/demo.py).

    docker compose exec api python -m scripts.seed_demo_players

Run it after the content seed. Running it again rebuilds the three accounts from the start, so a
demo that went wrong is one command away from a clean state. The NPC answers are written in advance:
seeding makes no AI call. The login page shows the players only while DEMO_MODE=true.

With --missing-only it does nothing unless demo mode is on, and then creates only the players that
are not there yet. docker-compose.yml runs it like that at every start, so the demo players are
always there and what was played in them is kept.
"""

import argparse

from app.content.seed import seed_content
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.demo import DEMO_PLAYERS, add_missing_demo_players, demo_enabled, seed_demo_players


def add_missing() -> None:
    if not demo_enabled(get_settings()):
        return
    with SessionLocal() as db:
        added = add_missing_demo_players(db)
    names = ", ".join(player.character.character_name for player in added)
    print(f"Demo players added: {names}" if added else "Demo players are already there.")


def rebuild() -> None:
    with SessionLocal() as db:
        # The quests must be in the database before anyone can play them
        seed_content(db)
        seed_demo_players(db)
    for player in DEMO_PLAYERS:
        print(f"{player.label}: {player.character.character_name} ({player.email})")
    settings = get_settings()
    if not settings.demo_mode:
        print("DEMO_MODE is off: set DEMO_MODE=true in .env and restart the API to see them on the login page.")
    elif not demo_enabled(settings):
        print("ENVIRONMENT is production: the login page never shows the demo players there.")


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create the demo players for the presentation.")
    parser.add_argument(
        "--missing-only",
        action="store_true",
        help="in demo mode, create only the players that do not exist yet; otherwise do nothing",
    )
    if parser.parse_args(arguments).missing_only:
        add_missing()
    else:
        rebuild()


if __name__ == "__main__":
    main()
