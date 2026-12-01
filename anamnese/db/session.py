from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from anamnese.settings import settings

@lru_cache(maxsize=4)
def factory_for(url):
    engine = create_engine(url, pool_pre_ping=True, echo=False, hide_parameters=True, connect_args={'connect_timeout':5})
    return sessionmaker(engine, expire_on_commit=False)

def session_factory():
    return factory_for(settings().database_url)
