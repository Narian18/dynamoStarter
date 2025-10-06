import logging
from http import HTTPStatus

from fastapi import HTTPException
from starlette.requests import Request

from backend.models.auth import AuthSession, AuthUser


def get_current_user(request: Request) -> AuthUser:
    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED)

    session = AuthSession.get_by_id(id=session_id)
    if not session:
        raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED)

    user = AuthUser.get_by_id(id=session.user_id)
    if not user:
        logging.warning(f"Session {session_id} references a non-existent user")
        raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED)

    return user
