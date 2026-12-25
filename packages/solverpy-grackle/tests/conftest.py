import os
import pytest
from pathlib import Path

_GRACKLE_TESTS = str(Path(__file__).parent)

# The repository's shared test data (tests/data at the repo root). The root
# conftest.py points SOLVERPY_BENCHMARKS and SOLVERPY_DB there too, but pytest
# loads it only under the root config; started with this package's own config
# (`pytest packages/solverpy-grackle/tests`, or from the package directory) it
# never runs, and the integration tests then look for their problems in cwd.
_DATA_DIR = Path(__file__).parents[3] / "tests" / "data"


def pytest_configure(config):
   config.addinivalue_line("markers",
                           "grackle: marks tests as grackle tests")


def pytest_collection_modifyitems(items):
   for item in items:
      if str(item.fspath).startswith(_GRACKLE_TESTS):
         item.add_marker(pytest.mark.grackle)


@pytest.fixture(autouse=True, scope="session")
def grackle_test_env():
   """Set SOLVERPY_BENCHMARKS and SOLVERPY_DB to the repository's test data for
   the whole session, whichever pytest config is in use; restore them after."""
   prev = {k: os.environ.get(k) for k in ("SOLVERPY_BENCHMARKS", "SOLVERPY_DB")}
   os.environ["SOLVERPY_BENCHMARKS"] = str(_DATA_DIR / "problems")
   os.environ["SOLVERPY_DB"] = str(_DATA_DIR / "solverpy_db")
   yield
   for k, v in prev.items():
      if v is None:
         os.environ.pop(k, None)
      else:
         os.environ[k] = v
