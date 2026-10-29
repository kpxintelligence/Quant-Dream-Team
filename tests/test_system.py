"""Offline test entry point. Never reads host broker keys or starts trading services."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    with (
        patch(
            "socket.create_connection",
            side_effect=AssertionError("Network is forbidden in unit tests"),
        ),
        patch(
            "urllib.request.urlopen",
            side_effect=AssertionError("Network is forbidden in unit tests"),
        ),
    ):
        suite = unittest.TestLoader().discover(str(ROOT / "tests"), pattern="test_*.py")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
