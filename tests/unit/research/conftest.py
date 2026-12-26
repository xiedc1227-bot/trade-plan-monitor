import json
from pathlib import Path

import pytest


@pytest.fixture
def sample():
    path = Path(__file__).parents[2] / "fixtures" / "research" / "coverage.json"
    return json.loads(path.read_text(encoding="utf-8"))
