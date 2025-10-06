from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Annotated

from boto3.dynamodb.conditions import Attr
from fastapi import FastAPI, HTTPException, Form, Depends
from starlette.responses import Response

from backend.auth import get_current_user


def create_app():
    app = FastAPI()

    @app.get("/")
    async def home():
        return {}

    @app.post("/login")
    async def login(username: Annotated[str, Form()], password: Annotated[str, Form()], response: Response):
        from backend.models.auth import AuthUser, AuthSession

        user = AuthUser.get_one_filtered(Attr("username").eq(username))
        if not user:
            raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED, detail="Invalid username or password")

        hashed_password = AuthUser.hash_password(password)
        if hashed_password != user.password_hash:
            raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED, detail="Invalid username or password")

        # create a session, return its id
        EXPIRY_DAYS = 1
        expiry = (datetime.now() + timedelta(days=EXPIRY_DAYS)).isoformat()
        session = AuthSession(user_id=user.id, expiry=expiry)
        session.save()

        # set an auth cookie
        response.set_cookie(
            key="session_id",
            value=session.id,
            httponly=True,
            samesite="lax",
            max_age=60 * 60 * 24 * EXPIRY_DAYS
        )

        return "Success"

    @app.get("/users/me")
    async def read_users_me(current_user = Depends(get_current_user)):
        return current_user

    return app


app = create_app()
