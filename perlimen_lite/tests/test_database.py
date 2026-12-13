from importlib import import_module
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from perlimen_lite.database import DOMAINS, endpoint, migration_config


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://127.0.0.1:5432/legacy",
        "postgresql://postgres.default:5432/perlimen_lite",
        "postgresql://root@127.0.0.1:5432/perlimen_lite",
        "postgresql://127.0.0.1:5432/perlimen_lite?host=legacy",
        "sqlite:///perlimen_lite",
    ],
)
def test_reject_non_lite_endpoint(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("PERLIMEN_LITE_DATABASE_URL", url)
    with pytest.raises(ValueError, match="without credentials"):
        endpoint()


@pytest.mark.parametrize("domain", DOMAINS)
def test_packaged_migrations_resolve_outside_the_checkout(
    domain: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    scripts = ScriptDirectory.from_config(migration_config(domain))
    module_file = import_module(domain).__file__
    assert module_file is not None
    assert Path(scripts.dir).is_relative_to(Path(module_file).parent)
    assert (Path(scripts.dir) / "env.py").is_file()
    assert len(scripts.get_heads()) == 1
