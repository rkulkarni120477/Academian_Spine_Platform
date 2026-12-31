import uuid
from importlib.resources import files
from pathlib import Path

import pytest
import sqlalchemy as sa
from cryptography.hazmat.primitives.asymmetric import rsa
from postgres_cluster import disposable_cluster

from alembic import command
from alembic.config import Config

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def signing_key():
    # Ephemeral synthetic JWT test key, never written to disk.
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def migrate(engine, revision="head"):
    config = Config(str(BACKEND / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


@pytest.fixture(scope="session")
def postgres():
    with disposable_cluster() as url:
        admin = sa.create_engine(url, isolation_level="AUTOCOMMIT")
        try:
            with admin.connect() as connection:
                connection.exec_driver_sql(
                    files("spine_platform.db").joinpath("roles.sql").read_text(),
                    execution_options={"no_parameters": True},
                )
                for name, group in [
                    ("test_api", "spine_api"),
                    ("test_worker", "spine_worker"),
                    ("test_human", "spine_human_approver"),
                    ("test_importer", "spine_reference_importer"),
                    ("test_migrator", "spine_migrator"),
                ]:
                    connection.exec_driver_sql(f'CREATE ROLE "{name}" LOGIN IN ROLE "{group}"')
            yield admin
        finally:
            admin.dispose()


@pytest.fixture
def empty_database(postgres):
    name = "spine_c_test_" + uuid.uuid4().hex
    with postgres.connect() as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{name}" OWNER spine_schema_owner')
    url = postgres.url.set(database=name)
    engine = sa.create_engine(url, hide_parameters=True)
    try:
        yield engine
    finally:
        engine.dispose()
        with postgres.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def migrated_template(postgres):
    name = "spine_c_template_" + uuid.uuid4().hex
    with postgres.connect() as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{name}" OWNER spine_schema_owner')
    engine = sa.create_engine(postgres.url.set(database=name), hide_parameters=True)
    try:
        migrate(engine)
    finally:
        engine.dispose()
    yield name
    with postgres.connect() as connection:
        connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture
def database(postgres, migrated_template):
    name = "spine_c_test_" + uuid.uuid4().hex
    with postgres.connect() as connection:
        connection.exec_driver_sql(
            f'CREATE DATABASE "{name}" WITH TEMPLATE "{migrated_template}" OWNER spine_schema_owner'
        )
    engine = sa.create_engine(postgres.url.set(database=name), hide_parameters=True)
    try:
        yield engine
    finally:
        engine.dispose()
        with postgres.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
