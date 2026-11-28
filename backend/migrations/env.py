from alembic import context
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import enabled, engine
from app.database.schema import metadata

if not enabled():
    raise SystemExit("DB_ENABLED=true 설정이 필요합니다.")

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    try:
        with engine().connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    except (SQLAlchemyError, ValueError):
        raise SystemExit("데이터베이스 접속 또는 마이그레이션에 실패했습니다.") from None

