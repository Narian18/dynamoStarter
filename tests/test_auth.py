from http import HTTPStatus

from backend.tests.common import login


def test_app(client):
    response = client.get("/")

    assert response.status_code == HTTPStatus.OK


def test_login(client):
    """
    This just calls login because all the asserts are in there
    """
    login(client)


def test_user(client):
    login(client)

    response = client.get("/users/me")
    assert response.status_code == HTTPStatus.OK

    payload = response.json()
    assert payload["username"] == "test", payload
    assert payload["email"] == "test@test.com", payload
