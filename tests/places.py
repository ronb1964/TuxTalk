"""Where the checkout's files are, for every test wherever it sits in tests/:
a test that found them from its own place would lose them on moving into a
folder of tests/."""
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
SRC = ROOT / "src" / "tuxtalk"
DATA = TESTS / "data"
