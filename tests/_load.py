"""Load cmon.py as a module, without running it."""
import importlib.util
from pathlib import Path

CMON = Path(__file__).resolve().parent.parent / "cmon.py"


def load_cmon():
    spec = importlib.util.spec_from_file_location("cmon", CMON)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
