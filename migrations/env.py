from alembic import context
from sqlalchemy import create_engine
from anamnese.db.models import Base
from anamnese.settings import settings

config=context.config
target_metadata=Base.metadata

def migrate(connection):
    context.configure(connection=connection,target_metadata=target_metadata,compare_type=True)
    with context.begin_transaction(): context.run_migrations()

if context.is_offline_mode():
    context.configure(url=settings().database_url,target_metadata=target_metadata,literal_binds=True,dialect_opts={'paramstyle':'named'})
    with context.begin_transaction(): context.run_migrations()
elif config.attributes.get('connection') is not None:
    migrate(config.attributes['connection'])
else:
    engine=create_engine(settings().database_url,hide_parameters=True)
    with engine.connect() as connection: migrate(connection)
    engine.dispose()
