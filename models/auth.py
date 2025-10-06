import hashlib
import hmac
from uuid import uuid4

from pydantic import BaseModel, Field

from backend.models.base import DynamoDBBase, table_name


class AuthUser(BaseModel, DynamoDBBase):
    __tablename__: str = table_name("auth_user")
    __pk__: str = "id"

    username: str
    email: str
    password_hash: str | None = None

    id: str = Field(default_factory=lambda: str(uuid4()))

    @staticmethod
    def hash_password(password: str):
        secret_key = "secret"

        secret_key_bytes = secret_key.encode('utf-8')
        message_bytes = password.encode('utf-8')

        hmac_object = hmac.new(secret_key_bytes, message_bytes, hashlib.sha256)

        return hmac_object.hexdigest()

    def set_password(self, password: str):
        self.password_hash = self.hash_password(password)


class AuthSession(BaseModel, DynamoDBBase):
    __tablename__ = table_name("session")
    __pk__ = "id"

    user_id: str
    expiry: str

    id: str = Field(default_factory=lambda: str(uuid4()))
