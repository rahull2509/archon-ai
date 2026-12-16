"""Fixtures for live PostgreSQL/PostGIS + Redis integration and tenant-isolation tests.

Required environment variables:
  * ``ARCHON_TEST_MIGRATOR_DATABASE_URL``: ``archon_migrator`` asyncpg URL (DDL / Alembic)
  * ``ARCHON_TEST_DATABASE_URL``: ``archon_app`` asyncpg URL (least-privilege runtime role)
  * ``ARCHON_TEST_REDIS_URL`` (optional): Redis URL for full /readyz integration test
  * ``ARCHON_REQUIRE_INTEGRATION=1`` (set in CI): fail instead of skipping if URLs are absent.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from archon_api.core.db.engine import create_db_engine, create_session_factory

API_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = API_ROOT / "alembic.ini"


def _require_or_skip(env_var: str) -> str:
    value = os.environ.get(env_var, "").strip()
    if value:
        return value
    msg = (
        f"{env_var} is not set; start PostGIS/Redis (infra/docker/docker-compose.yml) "
        "to run integration tests."
    )
    if os.environ.get("ARCHON_REQUIRE_INTEGRATION") == "1":
        pytest.fail(f"ARCHON_REQUIRE_INTEGRATION=1 but {msg}")
    pytest.skip(msg)


def run_alembic(*args: str, migrator_url: str) -> subprocess.CompletedProcess[str]:
    """Run Alembic CLI in a clean subprocess using the migrator role URL."""
    env = {**os.environ, "ARCHON_MIGRATOR_DATABASE_URL": migrator_url}
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), *args],
        cwd=str(API_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session")
def migrator_url() -> str:
    return _require_or_skip("ARCHON_TEST_MIGRATOR_DATABASE_URL")


@pytest.fixture(scope="session")
def app_db_url() -> str:
    return _require_or_skip("ARCHON_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def redis_url() -> str | None:
    val = os.environ.get("ARCHON_TEST_REDIS_URL", "").strip()
    return val or None


@pytest.fixture(scope="session")
def migrated_database(migrator_url: str) -> str:
    """Upgrade the test database to head using archon_migrator before running tests."""
    res = run_alembic("upgrade", "head", migrator_url=migrator_url)
    assert res.returncode == 0, f"alembic upgrade head failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    return migrator_url


@pytest.fixture(scope="session")
def alembic_runner(migrated_database: str):
    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        return run_alembic(*args, migrator_url=migrated_database)

    return _run


@pytest_asyncio.fixture
async def app_engine(app_db_url: str, migrated_database: str) -> AsyncIterator[AsyncEngine]:
    _ = migrated_database
    engine = create_db_engine(app_db_url, pool_size=5, max_overflow=5)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def migrator_engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    engine = create_db_engine(migrated_database, pool_size=2, max_overflow=2)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def app_session_factory(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(app_engine)
