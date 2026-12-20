from __future__ import annotations

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("alembic")

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import BACKEND_ROOT
from app.db import models


def test_migration_matches_models(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    monkeypatch.setenv("KS_DATABASE_URL", url)
    from app.core.config import get_settings

    get_settings.cache_clear()
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    migrated = inspect(create_engine(url))
    declared = models.Base.metadata
    assert set(migrated.get_table_names()) - {"alembic_version"} == set(declared.tables)
    for name, table in declared.tables.items():
        assert {c["name"] for c in migrated.get_columns(name)} == {c.name for c in table.columns}
    command.downgrade(config, "base")
    assert set(inspect(create_engine(url)).get_table_names()) == {"alembic_version"}
    get_settings.cache_clear()
