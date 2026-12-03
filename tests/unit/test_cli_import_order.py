"""CLI import-order regressions."""

from __future__ import annotations

import os
import subprocess
import sys


def test_importing_cli_does_not_initialize_matplotlib_backend() -> None:
    """The GUI must choose Qt6 before importing runtime.graphics/pyplot."""
    code = (
        "import sys; "
        "import malt.cli; "
        "assert 'malt.runtime.graphics' not in sys.modules; "
        "assert 'matplotlib.pyplot' not in sys.modules"
    )
    env = os.environ.copy()
    subprocess.run([sys.executable, "-c", code], check=True, env=env)
