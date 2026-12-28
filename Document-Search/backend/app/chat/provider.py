import json
from collections.abc import AsyncIterator, Callable

import httpx


class ReasoningFilter:
    """Remove Qwen ``<think>`` blocks, including tags split across stream chunks."""

    def __init__(self, *, expect_unmarked_preamble: bool = False) -> None:
        self.pending = ""
        self.in_reasoning = False
        self.classifying_prefix = expect_unmarked_preamble

    def feed(self, fragment: str) -> str:
        self.pending += fragment
        visible: list[str] = []
        if self.classifying_prefix:
            openings = [
                (position, marker)
                for marker in ("<think>", "</think>")
                if (position := self.pending.find(marker)) >= 0
            ]
            if not openings:
                return ""
            position, marker = min(openings, key=lambda match: match[0])
            self.pending = self.pending[position + len(marker) :]
            self.in_reasoning = marker == "<think>"
            self.classifying_prefix = False
            if self.in_reasoning:
                return ""
        while self.pending:
            marker = "</think>" if self.in_reasoning else "<think>"
            position = self.pending.find(marker)
            if position >= 0:
                if not self.in_reasoning:
                    visible.append(self.pending[:position])
                self.pending = self.pending[position + len(marker) :]
                self.in_reasoning = not self.in_reasoning
                continue
            overlap = min(len(marker) - 1, len(self.pending))
            while overlap and not marker.startswith(self.pending[-overlap:]):
                overlap -= 1
            safe = self.pending[:-overlap] if overlap else self.pending
            self.pending = self.pending[-overlap:] if overlap else ""
            if not self.in_reasoning:
                visible.append(safe)
            break
        return "".join(visible)

    def finish(self) -> str:
        tail = "" if self.in_reasoning else self.pending
        self.pending = ""
        return tail


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: int,
        keep_alive: str,
        temperature: float,
        context_window: int,
        output_tokens: int,
    ):
        self.base_url = str(base_url).rstrip("/")
        self.model, self.keep_alive = model, keep_alive
        self.timeout, self.temperature = timeout, temperature
        self.context_window, self.output_tokens = context_window, output_tokens
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(timeout))

    def _uses_thinking_channel(self) -> bool:
        name = self.model.casefold()
        return name.startswith(("qwen3", "deepseek-r1", "qwq")) and (
            "instruct" not in name
        )

    async def status(self) -> dict:
        try:
            response = await self.client.get(f"{self.base_url}/api/tags", timeout=5)
            response.raise_for_status()
            names = {item.get("name") for item in response.json().get("models", [])}
            return {
                "available": True,
                "model": self.model,
                "model_available": self.model in names,
            }
        except (httpx.HTTPError, ValueError):
            return {"available": False, "model": self.model, "model_available": False}

    async def stream(
        self,
        messages: list[dict],
        on_progress: Callable[[str, int], None] | None = None,
    ) -> AsyncIterator[str]:
        uses_thinking = self._uses_thinking_channel()
        reasoning_filter = ReasoningFilter(expect_unmarked_preamble=uses_thinking)
        strip_leading = True
        hidden_chunks = 0

        def visible_text(fragment: str) -> str:
            nonlocal strip_leading
            if strip_leading:
                fragment = fragment.lstrip()
                if fragment:
                    strip_leading = False
            return fragment

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.context_window,
                "num_predict": self.output_tokens,
            },
        }
        if uses_thinking:
            # Qwen3 on Ollama 0.40 can emit an orphan </think> before its
            # answer. ReasoningFilter holds the unmarked prefix and discards
            # it when that boundary arrives.
            payload["think"] = False

        async with self.client.stream(
            "POST",
            f"{self.base_url}/api/chat",
            json=payload,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                part = json.loads(line)
                message = part.get("message", {})
                if message.get("thinking"):
                    hidden_chunks += 1
                    if on_progress is not None:
                        on_progress("thinking", hidden_chunks)
                text = message.get("content", "")
                if text:
                    visible = visible_text(reasoning_filter.feed(text))
                    if visible:
                        yield visible
                    elif on_progress is not None:
                        hidden_chunks += 1
                        on_progress("thinking", hidden_chunks)
                if part.get("done"):
                    break
            tail = visible_text(reasoning_filter.finish())
            if tail:
                yield tail

    async def close(self):
        await self.client.aclose()
