"""The frontend is always revalidated, so an update never mixes old and new files (#115).

Without Cache-Control a browser may keep using a cached page without asking the server; after an
update it loaded the new dialogue.js with the old dialogue.html and the page stopped loading.
"""

import pytest

from app.core.frontend import FRONTEND_CACHE_CONTROL


@pytest.mark.parametrize(
    "path",
    ["/", "/pages/dialogue.html", "/js/pages/dialogue.js", "/js/app.js", "/css/main.css", "/assets/logo.svg"],
)
def test_every_frontend_file_must_be_revalidated(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == FRONTEND_CACHE_CONTROL == "no-cache"
    # What the browser revalidates with
    assert response.headers["ETag"]
    assert response.headers["Last-Modified"]


def test_an_unchanged_file_costs_only_a_304_without_a_body(client):
    first = client.get("/js/pages/dialogue.js")

    again = client.get("/js/pages/dialogue.js", headers={"If-None-Match": first.headers["ETag"]})

    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["Cache-Control"] == "no-cache"


def test_a_changed_file_is_sent_again(client):
    response = client.get("/js/pages/dialogue.js", headers={"If-None-Match": '"an-old-version"'})

    assert response.status_code == 200
    assert response.content


def test_api_answers_are_left_as_they_were(client):
    response = client.get("/api/health")

    assert "Cache-Control" not in response.headers
