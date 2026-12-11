from alembic import context

from piap.db import engine, settings
from piap.models import Base
from piap import commerce_models, integrity_models, operations_models, security_models  # Register business tables on shared metadata.

if context.is_offline_mode():
    context.configure(
        url=settings.database_url.get_secret_value(),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
