"""Create the three demo players for the presentation (app/services/demo.py).

    docker compose exec api python -m scripts.seed_demo_players

Run it after the content seed. Running it again rebuilds the three accounts from the start, so a
demo that went wrong is one command away from a clean state. The NPC answers are written in advance:
seeding makes no AI call. The login page shows the players only while DEMO_MODE=true.
"""

from app.content.seed import seed_content
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.demo import DEMO_PLAYERS, demo_enabled, seed_demo_players


def main() -> None:
    with SessionLocal() as db:
        # The quests must be in the database before anyone can play them
        seed_content(db)
        seed_demo_players(db)
    for player in DEMO_PLAYERS:
        print(f"{player.label}: {player.character.character_name} ({player.email})")
    if not demo_enabled(get_settings()):
        print("DEMO_MODE is off: set DEMO_MODE=true in .env and restart the API to see them on the login page.")


if __name__ == "__main__":
    main()
