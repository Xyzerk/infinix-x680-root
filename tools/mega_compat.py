"""Compatibility helpers for the legacy mega.py dependency."""


def ensure_asyncio_coroutine():
    """Restore the decorator removed in Python 3.11 for tenacity <6."""
    import asyncio
    import types

    if not hasattr(asyncio, "coroutine"):
        asyncio.coroutine = types.coroutine
