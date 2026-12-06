import asyncio
import sys
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mega_compat import ensure_asyncio_coroutine  # noqa: E402


class MegaCompatTests(unittest.TestCase):
    def test_restores_asyncio_coroutine_for_legacy_tenacity(self):
        original = getattr(asyncio, "coroutine", None)
        if hasattr(asyncio, "coroutine"):
            del asyncio.coroutine

        try:
            ensure_asyncio_coroutine()
            self.assertIs(asyncio.coroutine, types.coroutine)
        finally:
            if original is None:
                del asyncio.coroutine
            else:
                asyncio.coroutine = original


if __name__ == "__main__":
    unittest.main()
