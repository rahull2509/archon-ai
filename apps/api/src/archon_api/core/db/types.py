"""Custom PostgreSQL SQLAlchemy column types."""

from __future__ import annotations

from typing import Any

from sqlalchemy.types import UserDefinedType


class CIText(UserDefinedType[str]):
    """PostgreSQL ``citext`` case-insensitive text column type."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "CITEXT"
