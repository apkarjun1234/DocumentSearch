from collections.abc import AsyncIterator

import httpx


class ReasoningFilter:
    """Remove Qwen ``<think>`` blocks, including tags split across stream chunks."""

    def __init__(self) -> None:
        self.pending = ""
        self.in_reasoning = False

    def feed(self, fragment: str) -> str:
        self.pending += fragment
        visible: list[str] = []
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

    async def stream(self, messages: list[dict]) -> AsyncIterator[str]:
        reasoning_filter = ReasoningFilter()
        async with self.client.stream(
            "POST",
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": True,
                "think": False,
                "keep_alive": self.keep_alive,
                "options": {
                    "temperature": self.temperature,
                    "num_ctx": self.context_window,
                    "num_predict": self.output_tokens,
                },
            },
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                import json

                part = json.loads(line)
                text = part.get("message", {}).get("content", "")
                if text:
                    visible = reasoning_filter.feed(text)
                    if visible:
                        yield visible
                if part.get("done"):
                    break
            tail = reasoning_filter.finish()
            if tail:
                yield tail

    async def close(self):
        await self.client.aclose()
