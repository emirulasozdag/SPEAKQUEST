"""An unknown page gets the game's own 404 page; an unknown API address keeps the JSON error (#118)."""

import pytest


@pytest.mark.parametrize("path", ["/pages/no-such-page.html", "/no-such-thing", "/pages/quests/1"])
def test_an_unknown_page_gets_the_404_page(client, path):
    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "This page is not in the notebook" in response.text
    # Like every other page it is revalidated (#115) and carries the CSP
    assert response.headers["Cache-Control"] == "no-cache"
    assert "Content-Security-Policy" in response.headers


@pytest.mark.parametrize("path", ["/api/no-such-thing", "/api", "/api/quests/no/such/route"])
def test_an_unknown_api_address_keeps_the_json_error(client, path):
    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["detail"] == "Not Found"
