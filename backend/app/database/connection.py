import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker


@lru_cache(maxsize=1)
def configuration():
    local = dotenv_values(Path(__file__).resolve().parents[2] / ".env", interpolate=False)
    return {key: os.environ.get(key, local.get(key) or "") for key in (
        "DB_ENABLED", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"
    )}


def enabled():
    return configuration()["DB_ENABLED"].strip().lower() in {"true", "1", "yes"}


@lru_cache(maxsize=1)
def engine():
    settings = configuration()
    required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    if not all(settings[key] for key in required):
        raise ValueError("데이터베이스 연결 설정이 부족합니다.")
    url = URL.create("postgresql+psycopg", host=settings["DB_HOST"],
                     port=int(settings["DB_PORT"] or "5432"), database=settings["DB_NAME"],
                     username=settings["DB_USER"], password=settings["DB_PASSWORD"])
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2, pool_timeout=3,
                         hide_parameters=True, connect_args={"connect_timeout": 3,
                         "options": "-c timezone=UTC -c statement_timeout=8000"})


@lru_cache(maxsize=1)
def sessions():
    return sessionmaker(engine())

