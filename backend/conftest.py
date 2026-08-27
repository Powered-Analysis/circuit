import sys
from pathlib import Path

# Ensure `import app` works even when the package hasn't been editable-installed
# (e.g. running `pytest` directly without `uv sync`), decoupling suite runnability
# from install state.
sys.path.insert(0, str(Path(__file__).resolve().parent))
