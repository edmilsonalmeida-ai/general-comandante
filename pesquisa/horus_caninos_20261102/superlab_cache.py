"""SUPERLAB — stub de cache local para JATS (melhoria futura).
Quando implementado, salvará XML hasheado em .cache/ para reduzir chamadas repetidas.
Atualmente apenas documenta a interface.
"""
from pathlib import Path
import hashlib

CACHE_DIR = Path(".cache")

def cache_key(pmcid: str) -> Path:
    """Caminho esperado para o cache de um PMCID."""
    return CACHE_DIR / f"jats_{pmcid}.xml"

def is_cached(pmcid: str) -> bool:
    """Verifica se existe cache local válido (stub)."""
    return cache_key(pmcid).exists()

def store_cache(pmcid: str, raw: bytes) -> str:
    """Armazena e retorna o hash (stub — não escreve ainda)."""
    return hashlib.sha256(raw).hexdigest()
