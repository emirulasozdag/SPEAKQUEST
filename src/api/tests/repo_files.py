"""Files of the repository outside src/api (docs/, .env.example, docker-compose.yml) for tests.

Locally and in CI the tests run in a full checkout. The API container mounts only src/api and
src/frontend, so there these files do not exist: a test that needs one is skipped with a reason
instead of breaking the whole run with an error during collection (#23). In CI a missing file
is a failure, never a skip, so these tests cannot silently stop running there.
"""

import os
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]


def _repo_root() -> Path | None:
    root = API_DIR.parent.parent
    return root if (root / "docker-compose.yml").is_file() else None


REPO_ROOT = _repo_root()


def can_read_repo_files() -> bool:
    """False only where repo_file() would skip: for code that runs while pytest collects tests,
    such as a parametrize list, where a skip would break the whole module."""
    return REPO_ROOT is not None or bool(os.environ.get("CI"))


def repo_file(*parts: str) -> Path:
    """The path of a file in the repository, e.g. repo_file("docs", "demo.md").

    Skips the calling test when the repository is not there (inside the API container)."""
    if REPO_ROOT is None:
        reason = f"needs the full repository checkout, not found above {API_DIR}"
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(reason)
    return REPO_ROOT.joinpath(*parts)
