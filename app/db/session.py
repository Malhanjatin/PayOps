"""Database engine and per-request sessions (sync, see docs/decisions/0001)."""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # Created on first use, not at import time, so importing the app never needs a database.
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,  # drop dead pooled connections instead of failing a request
        connect_args={"connect_timeout": 5},
    )


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
