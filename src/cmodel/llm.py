"""Stable public LLM API backed by the internal Ollama provider."""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import AsyncIterator, Iterator
from typing import Any, Protocol

from .capabilities import require_cap


class LLMProvider(Protocol):
    def stream(self, messages: list[dict[str, str]], **options: Any) -> AsyncIterator[str]: ...


class OllamaProvider:
    def __init__(self) -> None:
        from .config import load_config

        config = load_config(create=False)
        from ._llm.client import LlmClient

        self.client = LlmClient(config.ollama.host, config.core.timeout_s)
        self.core = config.core

    async def stream(self, messages: list[dict[str, str]], **options: Any) -> AsyncIterator[str]:
        model = options.pop("model", None) or self.core.model
        settings = {
            "think": self.core.think,
            "options": {
                "keep_alive": self.core.keep_alive,
                "num_predict": self.core.num_predict,
                "num_ctx": self.core.num_ctx,
                "temperature": self.core.temperature,
            },
        }
        think = options.get("think", settings["think"])
        request_options = options.get("options", settings["options"])
        stream = self.client.chat_stream(
            messages, model=model, think=think, options=request_options
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text


def _options(overrides: dict[str, Any]) -> dict[str, Any]:
    options = {key: value for key, value in overrides.items() if value is not None}
    generation = {
        key: options.pop(key)
        for key in tuple(options)
        if key in {"keep_alive", "num_predict", "num_ctx", "temperature"}
    }
    if generation:
        options["options"] = generation
    return options


def _provider() -> OllamaProvider:
    require_cap("llm")
    return OllamaProvider()


def _iterate(source: AsyncIterator[str]) -> Iterator[str]:
    import queue

    pending: queue.Queue[tuple[bool, object]] = queue.Queue(maxsize=16)
    loop = asyncio.new_event_loop()
    stopped = threading.Event()

    async def emit(item: tuple[bool, object]) -> None:
        while not stopped.is_set():
            try:
                pending.put_nowait(item)
                return
            except queue.Full:
                await asyncio.sleep(0.01)

    async def consume() -> None:
        try:
            async for text in source:
                await emit((True, text))
        except BaseException as exc:
            await emit((False, exc))
        finally:
            await emit((False, None))

    def work() -> None:
        try:
            loop.run_until_complete(consume())
        except asyncio.CancelledError:
            pass
        finally:
            with contextlib.suppress(asyncio.CancelledError):
                loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    try:
        while True:
            try:
                success, value = pending.get(timeout=0.05)
            except queue.Empty:
                if not thread.is_alive():
                    raise RuntimeError("LLM stream worker stopped without a result") from None
                continue
            if value is None:
                break
            if not success:
                assert isinstance(value, BaseException)
                raise value
            assert isinstance(value, str)
            yield value
    finally:
        stopped.set()
        if loop.is_running():
            loop.call_soon_threadsafe(lambda: [task.cancel() for task in asyncio.all_tasks(loop)])
        thread.join()


def stream(
    prompt: str,
    *,
    model: str | None = None,
    think: bool | None = None,
    keep_alive: str | None = None,
    num_predict: int | None = None,
    num_ctx: int | None = None,
    temperature: float | None = None,
) -> Iterator[str]:
    provider = _provider()
    options = _options(
        {
            "model": model,
            "think": think,
            "keep_alive": keep_alive,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
            "temperature": temperature,
        }
    )

    source = provider.stream([{"role": "user", "content": prompt}], **options)
    return _iterate(source)


def ask(
    prompt: str,
    *,
    model: str | None = None,
    think: bool | None = None,
    keep_alive: str | None = None,
    num_predict: int | None = None,
    num_ctx: int | None = None,
    temperature: float | None = None,
) -> str:
    return "".join(
        stream(
            prompt,
            model=model,
            think=think,
            keep_alive=keep_alive,
            num_predict=num_predict,
            num_ctx=num_ctx,
            temperature=temperature,
        )
    )


class Chat:
    def __init__(
        self, messages: list[dict[str, str]] | None = None, *, model: str | None = None
    ) -> None:
        self.messages = list(messages or [])
        self.model = model

    def stream(self, prompt: str) -> Iterator[str]:
        provider = _provider()
        self.messages.append({"role": "user", "content": prompt})

        source = provider.stream(self.messages, model=self.model)

        def record() -> Iterator[str]:
            parts = []
            for text in _iterate(source):
                parts.append(text)
                yield text
            self.messages.append({"role": "assistant", "content": "".join(parts)})

        return record()

    def send(self, prompt: str) -> str:
        return "".join(self.stream(prompt))


def chat(messages: list[dict[str, str]], *, model: str | None = None) -> Chat:
    return Chat(messages, model=model)


def models() -> list[str]:
    provider = _provider()
    return [item.name for item in asyncio.run(provider.client.list_models())]


def pull(model: str) -> None:
    provider = _provider()

    async def download() -> None:
        async for _ in provider.client.pull_model(model):
            pass

    asyncio.run(download())


def show(model: str) -> dict[str, object]:
    provider = _provider()
    detail = asyncio.run(provider.client.show_model(model))
    return {
        "name": detail.name,
        "capabilities": sorted(detail.capabilities()),
        "details": dict(detail.details),
    }
