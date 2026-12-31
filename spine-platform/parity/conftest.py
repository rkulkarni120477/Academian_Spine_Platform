import shutil
import tempfile
from pathlib import Path

import pytest

from runner import HERE, run_oracle


@pytest.fixture(scope="session")
def reference_output():
    runs = HERE / ".runs"
    runs.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="oracle-", dir=runs))
    try:
        run_oracle(output)
        yield output
    finally:
        shutil.rmtree(output)
