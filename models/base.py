import logging
import os
from abc import ABC, abstractmethod
from dataclasses import asdict
from typing import Any, Self

import boto3
from boto3.dynamodb.conditions import ConditionBase
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.service_resource import Table, DynamoDBServiceResource


def table_name(base_name: str):
    table_prefix = os.getenv("TABLE_PREFIX", "test")
    environment = os.getenv("ENVIRONMENT", "test")

    return f"{table_prefix}_{environment}_{base_name}"


class DynamoDBBase(ABC):
    """
    NOTE: This is a naive approach that doesn't support compound indexes (i.e. groupings and sort key). So just
     key-value stuff
    """
    __tablename__: str
    __pk__: str

    # lazy attrs initialized in `init_dynamo`
    _resource: DynamoDBServiceResource | None
    _table: Table | None

    @abstractmethod
    def model_dump(self, *args, **kwargs) -> dict:
        raise NotImplementedError()

    # region setup methods
    def __init_subclass__(cls):
        """
        Ensures __tablename__ and __pk__ are defined, and gets a DynamoDB table reference on startup

        Unfortunately there's no straightforward way to produce linter warnings here because abc doesn't provide a way
         to mark class attributes as required
        """
        super().__init_subclass__()

        cls._table = None
        cls._resource = None

        errors: list[str] = []
        required_attrs = ("__tablename__", "__pk__")
        for attr in required_attrs:
            if getattr(cls, attr, None) is None:
                errors.append(attr)

        if errors:
            raise TypeError(f"{cls.__name__} must define class attributes {', '.join(errors)}")
        if not hasattr(cls, cls.__pk__):
            raise TypeError(f"Declared primary key {cls.__pk__} is not defined as an attribute on class {cls.__name__}")

    @classmethod
    def __get_or_create_table(cls, name: str, pk: str):
        table = cls.resource().Table(name)
        try:
            table.load()
            return table
        except ClientError as e:
            if e.response["Error"]["Code"] != "ResourceNotFoundException":
                raise

            logging.info(f'Creating table "{name}" with key "{pk}"')
            table = cls.resource().create_table(
                TableName=name,
                KeySchema=[{"AttributeName": pk, "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": pk, "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            )
            table.wait_until_exists()
            table.load()
            logging.info(f'Table "{name}" created successfully')

            return table

    @classmethod
    def __init_dynamo(cls):
        # This dict is a hack for testing
        dynamo_config = {"endpoint_url": os.getenv("DYNAMO_URL")} if os.getenv("DYNAMO_URL") else dict()

        cls._resource = boto3.resource("dynamodb", **dynamo_config)
        cls._table = cls.__get_or_create_table(cls.__tablename__, cls.__pk__)
    # endregion

    # region lazy attributes
    @classmethod
    def table(cls) -> Table:
        if not cls._table:
            cls.__init_dynamo()
        return cls._table

    @classmethod
    def resource(cls) -> DynamoDBServiceResource:
        if not cls._resource:
            cls.__init_dynamo()
        return cls._resource
    # endregion

    @property
    def primary_key(self) -> Any:
        return getattr(self, self.__pk__)

    # region crud
    @classmethod
    def all(cls) -> list[Self]:
        response = cls.table().scan()
        items = response["Items"]
        while "LastEvaluatedKey" in response:
            response = cls.table().scan(ExclusiveStartKey=response["LastEvaluatedKey"])
            items += response["Items"]

        return [cls(**item) for item in items]

    @classmethod
    def get_by_id(cls, *, id: str) -> Self:
        response = cls._table.get_item(Key={cls.__pk__: id})
        return cls(**response["Item"])

    @classmethod
    def get_by_ids(cls, *, ids: list[str]) -> list[Self]:
        if not len(ids):
            return []

        response = cls._resource.batch_get_item(
            RequestItems={cls.__tablename__: {"Keys": [{cls.__pk__: id} for id in ids]}}
        )
        items = response["Responses"][cls.__tablename__]
        while "LastEvaluatedKey" in response:
            response = cls._resource.batch_get_item(
                RequestItems={
                    cls.__tablename__: {"Keys": [{cls.__pk__: id} for id in ids]}
                },
                ExclusiveStartKey=response["LastEvaluatedKey"],
            )
            items += response["Responses"][cls.__tablename__]

        return [cls(**item) for item in items]

    # ToDo: `cls.__table.query` by compound index and by GSI (filter expression uses `Key()` rather than `Attr`)

    @classmethod
    def get_one_filtered(cls, filter_expression: ConditionBase) -> Self | None:
        """
        :param filter_expression: A boto filter made up of `Attr(<name1>).<condition1> & Attr(<name2>).<condition2>`
        :return: the first dynamodb item matching the filter
        """
        response = cls.table().scan(FilterExpression=filter_expression)
        if not (items := response["Items"]):
            return None
        else:
            return cls(**items[0])

    @classmethod
    def get_many_filtered(cls, *, filter_expression: ConditionBase) -> list[Self]:
        """
        :param filter_expression: A boto filter made up of `Attr(<name1>).<condition1> & Attr(<name2>).<condition2>`
        :return: list of dynamodb items matching the filter
        """
        response = cls.table().scan(FilterExpression=filter_expression)
        items = response["Items"]
        while "LastEvaluatedKey" in response:
            response = cls.table().scan(
                FilterExpression=filter_expression,
                ExclusiveStartKey=response["LastEvaluatedKey"],
            )
            items += response["Items"]

        return [cls(**item) for item in items]

    def save(self) -> dict:
        return self.table().put_item(Item=self.model_dump())

    @classmethod
    def save_many(cls, items: list[Self]):
        """
        FIXME: `batch_writer` will retry forever until it succeeds. Which means it can block forever.
         Retries only happen if AWS throttles access. So, if we ever start hitting throughput limits, then the
         batch_writer context manager needs to be wrapped in one that catches ClientError, and either tracks a
         `num_retries` or tracks a `job_start` and aborts when a given timeout is exceeded.
        """
        with cls.table().batch_writer(overwrite_by_pkeys=[cls.__pk__]) as batch:
            for item in items:
                batch.put_item(Item=asdict(item))

    def delete(self):
        return self.table().delete_item(Key=self.primary_key)

    @classmethod
    def delete_many(cls, items: list[Self]):
        """
        FIXME: `batch_writer` will retry forever until it succeeds. Which means it can block forever.
         Retries only happen if AWS throttles access. So, if we ever start hitting throughput limits, then the
         batch_writer context manager needs to be wrapped in one that catches ClientError, and either tracks a
         `num_retries` or tracks a `job_start` and aborts when a given timeout is exceeded.
        """
        with cls.table().batch_writer() as batch:
            for item in items:
                batch.delete_item(Key=item.primary_key)
    # endregion
