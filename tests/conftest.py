from typing import Generator

import pytest
from botocore.exceptions import ClientError
from starlette.testclient import TestClient

from backend.app import create_app

DYNAMO_TEST_URL = "http://localhost:8888"


@pytest.fixture(autouse=True)
def env_config(monkeypatch):
    monkeypatch.setenv("DYNAMO_URL", DYNAMO_TEST_URL)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fake")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("TABLE_PREFIX", "myapp")

    yield


@pytest.fixture(autouse=True)
def clean_dynamodb(env_config):
    import boto3

    dynamodb = boto3.client("dynamodb", endpoint_url=DYNAMO_TEST_URL)

    def clear_tables(table_cls):
        for subcls in table_cls.__subclasses__():
            clear_tables(subcls)

            try:
                dynamodb.delete_table(TableName=subcls.__tablename__)
            except ClientError:
                pass

            subcls._table = None

    from backend.models.base import DynamoDBBase
    clear_tables(DynamoDBBase)

    yield


@pytest.fixture()
def client() -> Generator[TestClient]:
    app = create_app()
    with TestClient(app) as c:
        yield c
