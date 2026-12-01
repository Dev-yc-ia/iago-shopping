"""Configuração explícita da raiz; nunca procura arquivos em antigos/."""
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env', override=False, encoding='utf-8-sig')

class ConfigurationError(RuntimeError):
    pass

@dataclass(frozen=True)
class Settings:
    database_url: str
    public_base_url: str = 'http://localhost:8502'
    invite_hours: int = 72

def settings():
    url = os.getenv('DATABASE_URL', '')
    if not url.startswith('postgresql+psycopg://'):
        raise ConfigurationError('Configure DATABASE_URL para PostgreSQL (psycopg) na raiz do projeto.')
    base = os.getenv('PUBLIC_BASE_URL', 'http://localhost:8502').rstrip('/')
    parsed = urlparse(base)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.query or parsed.fragment or parsed.username:
        raise ConfigurationError('PUBLIC_BASE_URL deve ser uma URL absoluta, sem credenciais ou parâmetros.')
    try:
        hours = int(os.getenv('INVITE_TTL_HOURS', '72'))
    except ValueError:
        raise ConfigurationError('INVITE_TTL_HOURS deve ser um inteiro.') from None
    if not 1 <= hours <= 720:
        raise ConfigurationError('INVITE_TTL_HOURS deve estar entre 1 e 720.')
    return Settings(url, base, hours)
