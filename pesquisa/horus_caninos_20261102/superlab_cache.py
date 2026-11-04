"""SUPERLAB — cache local para JATS.
Armazena XML hasheado em .cache/ (deve estar no .gitignore).
Uso opcional para reduzir dependência de disponibilidade momentânea da API.
"""
from pathlib import Path
import hashlib

CACHE_DIR = Path(".cache")

def ensure_cache_dir() -> None:
    """Cria o diretório de cache se não existir."""
    CACHE_DIR.mkdir(exist_ok=True)

def cache_key(pmcid: str) -> Path:
    """Caminho esperado para o cache de um PMCID."""
    return CACHE_DIR / f"jats_{pmcid}.xml"

def is_cached(pmcid: str) -> bool:
    """Verifica se existe cache local."""
    return cache_key(pmcid).exists()

def store_cache(pmcid: str, raw: bytes) -> str:
    """Armazena o XML e retorna o SHA-256."""
    ensure_cache_dir()
    path = cache_key(pmcid)
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()

def load_cache(pmcid: str) -> bytes | None:
    """Carrega o XML do cache ou None se não existir."""
    path = cache_key(pmcid)
    if path.exists():
        return path.read_bytes()
    return None
