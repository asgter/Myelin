from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import TypeVar


T = TypeVar("T")


def run_sync(awaitable: Awaitable[T]) -> T:
    """Run an async task from sync code using a single shared bridge."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)
    raise RuntimeError("run_sync() cannot be called while an event loop is already running.")
