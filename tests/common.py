from http import HTTPStatus

from starlette.testclient import TestClient

from backend.models.auth import AuthUser, AuthSession


def login(client: TestClient, *, username="test", email="test@test.com", password="secret"):
    """
    Creates a user and logs them in. client (: starlette.TestClient) automatically sets the session_id cookie so
     it will be there for all subsequent requests that use `client`
    :param client: test client injected into the test by pytest
    """
    test_user = AuthUser(username=username, email=email)
    test_user.set_password(password)
    test_user.save()

    response = client.post(
        "/login",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=f"username={username}&password={password}"
    )
    assert response.status_code == HTTPStatus.OK, f"{response.status_code} | {response.json()}"
    assert client.cookies.get("session_id")

    auth_sessions: list[AuthSession] = AuthSession.all()
    assert len(auth_sessions) == 1, auth_sessions
