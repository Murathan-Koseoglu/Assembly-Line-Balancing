"""Shared fixtures. The solver and heuristic folders are plain script folders, not packages."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for folder in ("solver", "heuristic"):
    sys.path.insert(0, str(ROOT / folder))


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


@pytest.fixture
def load():
    return read_json
