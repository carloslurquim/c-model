"""Synchronous iterator cleanup over asynchronous LLM providers."""

from __future__ import annotations

import asyncio
import threading

import pytest

from cmodel.llm import _iterate


def test_stream_propagates_provider_exception() -> None:
    async def source():  # type: ignore[no-untyped-def]
        yield "partial"
        raise RuntimeError("provider failed")

    stream = _iterate(source())
    assert next(stream) == "partial"
    with pytest.raises(RuntimeError, match="provider failed"):
        next(stream)


def test_stream_early_close_stops_worker() -> None:
    closed = threading.Event()

    async def source():  # type: ignore[no-untyped-def]
        try:
            while True:
                yield "token"
                await asyncio.sleep(0.001)
        finally:
            closed.set()

    stream = _iterate(source())
    assert next(stream) == "token"
    stream.close()
    assert closed.wait(2)
    assert closed.wait(2)


def test_stream_empty_and_normal_completion() -> None:
    async def empty():  # type: ignore[no-untyped-def]
        if False:
            yield ""

    assert list(_iterate(empty())) == []

    async def values():  # type: ignore[no-untyped-def]
        for index in range(50):
            yield str(index)

    assert list(_iterate(values())) == [str(index) for index in range(50)]
