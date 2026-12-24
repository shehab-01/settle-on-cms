"""Shared fixtures for the IEQAS tests.

Most tests need no database. Tests marked ``libreoffice`` are skipped when soffice is not installed;
tests marked ``db`` run only when IEQAS_TEST_DATABASE_URL names a Postgres migrated to head, and
every one of them runs in a transaction that is rolled back.
"""

import asyncio
import os
import sys
from pathlib import Path

import pytest

# models → database builds an engine from DATABASE_URL at import. Tests never use that engine, and
# must not pick up a real database from backend/.env, so give it a harmless default first.
os.environ.setdefault("DATABASE_URL", "postgresql://pytest:pytest@localhost/pytest")

from ieqas.forms import TEMPLATES_DIR as TEMPLATES  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def mapping_workbook_path() -> Path:
    """부록 A of the work order v2.3: the mapping workbook whose 'RuleEngine키' sheet the rule seed must reproduce."""
    matches = sorted(FIXTURES.glob("SettleOn_B안_매핑표*.xlsx"))
    assert matches, "mapping workbook missing from tests/fixtures"
    return matches[0]


@pytest.fixture(scope="session")
def template_path():
    def _path(track: str) -> Path:
        return TEMPLATES / f"{track}_2026.xlsx"

    return _path


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("IEQAS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("IEQAS_TEST_DATABASE_URL not set")
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


@pytest.fixture
def run_db(db_url):
    """``run_db(body)`` awaits ``body(session)`` in a transaction that is rolled back afterwards
    (commits inside become savepoints). The national rules of every year are seeded inside it first, if the
    stored ones differ from the files.
    """
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.pool import NullPool

    from ieqas.rules.loader import seed_years
    from seeds.rule_configs import is_current as rules_are_current
    from seeds.rule_configs import seed as seed_rules

    async def main(body):
        engine = create_async_engine(db_url, poolclass=NullPool)
        try:
            async with engine.connect() as conn:
                outer = await conn.begin()
                session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
                try:
                    for year in seed_years():
                        if not await rules_are_current(session, year):  # writing them again would lock out the
                            await seed_rules(session, year)  # tests running at the same time
                    await session.flush()
                    return await body(session)
                finally:
                    await session.close()
                    await outer.rollback()
        finally:
            await engine.dispose()

    # psycopg's async mode cannot run on Windows' default Proactor loop.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None

    def run(body):
        with asyncio.Runner(loop_factory=factory) as runner:
            return runner.run(main(body))

    return run
