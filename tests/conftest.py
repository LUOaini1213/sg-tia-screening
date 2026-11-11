import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def study():
    return json.loads((ROOT / "config" / "study.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def baseline():
    return json.loads((ROOT / "config" / "baseline_synthetic.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def results():
    from tia import pipeline
    return pipeline.run()
