"""Streaming coalescer and metrics tests."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

import pytest

from cml.llm.streaming import StreamChunk, StreamMetrics, coalesce


async def chunks(*items: tuple[str, float, dict[str, object]]) -> AsyncIterator[StreamChunk]:
    """Yield chunks with optional delays."""
    for text, delay, meta in items:
        await asyncio.sleep(delay)
        yield StreamChunk(text=text, meta=meta)


@pytest.mark.asyncio
async def test_first_token_is_immediate() -> None:
    started = time.perf_counter()
    stream = coalesce(chunks(("first", 0, {}), ("second", 0.2, {})))
    first = await anext(stream)
    assert first.text == "first"
    assert first.is_first
    assert time.perf_counter() - started < 0.05
    await stream.aclose()


@pytest.mark.asyncio
async def test_bounded_flush_rate_and_final_flush() -> None:
    events: list[tuple[str, float]] = []
    start = time.perf_counter()
    source = chunks(
        ("a", 0, {}),
        ("b", 0.001, {}),
        ("c", 0.001, {}),
        ("d", 0.001, {}),
        ("e", 0.001, {"eval_count": 5}),
    )
    async for chunk in coalesce(source, interval_ms=33):
        events.append((chunk.text, time.perf_counter() - start))
    assert events[0][0] == "a"
    assert "".join(text for text, _ in events) == "abcde"
    assert len(events) <= 3
    assert events[-1][0] != "a"


@pytest.mark.asyncio
async def test_empty_stream() -> None:
    collected = [chunk async for chunk in coalesce(chunks())]
    assert collected == []


@pytest.mark.asyncio
async def test_metrics_capture_ttft_and_meta() -> None:
    metrics = StreamMetrics()
    metrics.start()
    await asyncio.sleep(0.01)
    metrics.observe(StreamChunk(text="a"))
    metrics.observe(
        StreamChunk(
            text="b",
            meta={"eval_count": 2, "eval_duration": 100_000_000},
        )
    )
    assert metrics.ttft_s is not None and metrics.ttft_s >= 0.01
    assert metrics.chars == 2
    assert metrics.tokens == 2
    assert metrics.tokens_per_second == pytest.approx(20.0)
    assert metrics.snapshot()["chunks"] == 2
