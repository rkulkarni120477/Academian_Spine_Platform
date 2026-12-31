"""Connection injection for tests; CLI uses a migration-only Secrets Manager ARN."""

from sqlalchemy import text

from alembic import context

config = context.config


def migrate(connection):
    if context.is_offline_mode():
        raise RuntimeError("Phase C requires live schema preflight; offline migration is disabled")
    context.configure(connection=connection, target_metadata=None, transactional_ddl=True)
    with context.begin_transaction():
        connection.execute(text("SET LOCAL ROLE spine_schema_owner"))
        connection.execute(text("SET LOCAL search_path = public,pg_catalog"))
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Use live preflight against an authorized target database")
elif config.attributes.get("connection") is not None:
    migrate(config.attributes["connection"])
else:
    from spine_platform.db.session import migration_engine_from_environment

    engine = migration_engine_from_environment()
    try:
        with engine.begin() as connection:
            migrate(connection)
    finally:
        engine.dispose()
