import asyncio
import json

import httpx

from app.chat.provider import OllamaProvider, ReasoningFilter


def test_reasoning_filter_keeps_answer_and_handles_split_tags():
    reasoning_filter = ReasoningFilter()
    output = "".join(
        reasoning_filter.feed(fragment)
        for fragment in (
            "<thi",
            "nk>private analysis",
            " and hidden citation [S9]</think>",
            "Answer [S1]",
        )
    )
    output += reasoning_filter.finish()

    assert output == "Answer [S1]"


def test_reasoning_filter_preserves_regular_text_and_unclosed_reasoning_is_hidden():
    visible = ReasoningFilter()
    assert visible.feed("Normal answer") + visible.finish() == "Normal answer"

    hidden = ReasoningFilter()
    assert hidden.feed("<think>unfinished private reasoning") + hidden.finish() == ""


def test_reasoning_filter_drops_unmarked_prefix_before_orphan_closing_tag():
    reasoning_filter = ReasoningFilter(expect_unmarked_preamble=True)
    output = reasoning_filter.feed("Private preamble that must not leak")
    output += reasoning_filter.feed("</think>Grounded answer [S1]")
    output += reasoning_filter.finish()

    assert output == "Grounded answer [S1]"


def test_non_thinking_model_streams_tokens_immediately():
    requests = []

    def respond(_request):
        requests.append(json.loads(_request.content))
        lines = [
            json.dumps(
                {
                    "message": {"role": "assistant", "content": "Employees "},
                    "done": False,
                }
            ),
            json.dumps(
                {
                    "message": {"role": "assistant", "content": "get 18 days [S1]."},
                    "done": True,
                }
            ),
        ]
        return httpx.Response(200, text="\n".join(lines) + "\n")

    async def verify():
        provider = OllamaProvider(
            "http://ollama.test",
            "qwen2.5:3b",
            30,
            "30m",
            0.1,
            4096,
            1024,
        )
        await provider.client.aclose()
        provider.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        try:
            return [fragment async for fragment in provider.stream([])]
        finally:
            await provider.close()

    chunks = asyncio.run(verify())
    assert chunks == ["Employees ", "get 18 days [S1]."]
    assert "think" not in requests[0]


def test_provider_keeps_reasoning_channel_private_and_uses_supported_mode():
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        body = json.dumps(
            {
                "message": {
                    "role": "assistant",
                    "thinking": "private",
                    "content": "Answer [S1].",
                },
                "done": True,
            }
        )
        return httpx.Response(200, text=body + "\n")

    async def verify():
        provider = OllamaProvider(
            "http://ollama.test",
            "qwen3:4b",
            30,
            "5m",
            0.1,
            8192,
            1024,
        )
        await provider.client.aclose()
        provider.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        try:
            return "".join([fragment async for fragment in provider.stream([])])
        finally:
            await provider.close()

    assert asyncio.run(verify()) == "Answer [S1]."
    assert requests[0]["think"] is False


def test_provider_reports_hidden_reasoning_progress_without_leaking_text():
    events = []

    def respond(_request):
        lines = [
            json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "thinking": "private step",
                        "content": "",
                    },
                    "done": False,
                }
            ),
            json.dumps(
                {
                    "message": {"role": "assistant", "content": "Unmarked preamble "},
                    "done": False,
                }
            ),
            json.dumps(
                {
                    "message": {"role": "assistant", "content": "</think>Clean [S1]."},
                    "done": True,
                }
            ),
        ]
        return httpx.Response(200, text="\n".join(lines) + "\n")

    async def verify():
        provider = OllamaProvider(
            "http://ollama.test",
            "qwen3:4b",
            30,
            "30m",
            0.1,
            4096,
            1024,
        )
        await provider.client.aclose()
        provider.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        try:
            return "".join(
                [
                    fragment
                    async for fragment in provider.stream(
                        [],
                        on_progress=lambda stage, count: events.append((stage, count)),
                    )
                ]
            )
        finally:
            await provider.close()

    assert asyncio.run(verify()) == "Clean [S1]."
    assert events == [("thinking", 1), ("thinking", 2)]
