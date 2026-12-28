from __future__ import annotations

import asyncio

import pytest

from cmodel._llm.streaming import StreamChunk, StreamMetrics, coalesce
from cmodel.cli.commands.ask import _collect
from tests.support import chunks


async def test_stream_chunks_flush_in_order() -> None:
    events: list[str] = []
    source = chunks(
        ("a", 0, {}),
        ("b", 0.001, {}),
        ("c", 0.001, {}),
        ("d", 0.001, {}),
        ("e", 0.001, {"eval_count": 5}),
    )
    async for chunk in coalesce(source, interval_ms=33):
        events.append(chunk.text)
    assert "".join(events) == "abcde"
    assert len(events) <= 3
    assert events[0] == "a"
    assert [chunk.text async for chunk in coalesce(chunks())] == []


async def test_stream_metrics_capture_ttft_and_meta() -> None:
    metrics = StreamMetrics()
    metrics.start()
    await asyncio.sleep(0.01)
    metrics.observe(StreamChunk(text="a"))
    metrics.observe(StreamChunk(text="b", meta={"eval_count": 2, "eval_duration": 100_000_000}))
    assert metrics.ttft_s is not None and metrics.ttft_s >= 0.01
    assert metrics.chars == 2
    assert metrics.tokens == 2
    assert metrics.tokens_per_second == pytest.approx(20.0)
    assert metrics.snapshot()["chunks"] == 2


async def test_collect_preserves_slow_chunks_and_final_metrics() -> None:
    text, metrics = await _collect(
        chunks(
            ("one", 0, {}),
            (" two", 0.04, {}),
            (" three", 0.04, {}),
            (" four", 0.04, {}),
            (" five", 0.04, {}),
            ("", 0, {"eval_count": 5, "eval_duration": 100_000_000}),
        ),
        stream_output=False,
    )
    assert text == "one two three four five"
    assert metrics.tokens == 5
    assert metrics.tokens_per_second == pytest.approx(50.0)
