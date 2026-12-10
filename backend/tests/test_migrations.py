import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _alembic(*args, url):
    env = {**os.environ, "DATABASE_URL": url}
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True,
                          text=True)


def test_migrations_apply_and_match_models():
    url = f"sqlite:///{tempfile.mkdtemp()}/m.db"
    up = _alembic("upgrade", "head", url=url)
    assert up.returncode == 0, up.stderr
    check = _alembic("check", url=url)
    assert check.returncode == 0, check.stdout + check.stderr  # models and migrations agree
    down = _alembic("downgrade", "base", url=url)
    assert down.returncode == 0, down.stderr
