"""Tests for bounded retries of transient Gemini API responses."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.integrations.llm import LLMClient


@pytest.mark.parametrize("content", ['["not", "an", "object"]', "{ malformed", ""])
def test_extract_json_rejects_non_object_or_malformed_output(content):
    assert LLMClient()._extract_json(content) is None


@pytest.mark.asyncio
async def test_generation_deadline_cancels_hung_provider():
    async def wait_for_provider(**kwargs):
        await asyncio.Future()

    generate_content = AsyncMock(side_effect=wait_for_provider)
    client = LLMClient()
    client.GENERATION_DEADLINE_SECONDS = 0.01
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    with pytest.raises(RuntimeError, match="did not complete the agent request"):
        await client.generate("system", "request")

    generate_content.assert_awaited_once()


@pytest.mark.asyncio
async def test_generate_retries_transient_provider_errors(monkeypatch):
    temporary = RuntimeError("503 UNAVAILABLE")
    temporary.code = 503
    response = SimpleNamespace(
        text='{"ok": true}',
        usage_metadata=SimpleNamespace(prompt_token_count=2, candidates_token_count=3),
    )
    generate_content = AsyncMock(side_effect=[temporary, response])
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    sleep = AsyncMock()
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", sleep)
    monkeypatch.setattr("app.integrations.llm.random.uniform", lambda _a, _b: 0)

    result = await client.generate("system", "request", json_schema={"type": "object"})

    assert result.parsed_json == {"ok": True}
    assert result.total_tokens == 5
    assert result.usage_available is False  # The 503 leaves prior usage unknown.
    assert result.llm_calls == 2
    assert generate_content.await_count == 2
    sleep.assert_awaited_once_with(1)


@pytest.mark.asyncio
async def test_rate_limit_then_response_with_total_keeps_budget_measurable(monkeypatch):
    rejected = RuntimeError("429 RESOURCE_EXHAUSTED")
    rejected.code = 429
    response = SimpleNamespace(
        text='{"ok": true}',
        usage_metadata=SimpleNamespace(prompt_token_count=8, total_token_count=13),
    )
    generate_content = AsyncMock(side_effect=[rejected, response])
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", AsyncMock())

    result = await client.generate("system", "request", json_schema={"type": "object"})

    assert result.usage_available is True
    assert result.total_tokens == 13
    assert result.prompt_tokens == 8
    assert result.llm_calls == 2


@pytest.mark.asyncio
async def test_persistent_rate_limit_surfaces_actionable_error(monkeypatch):
    rejected = RuntimeError("429 RESOURCE_EXHAUSTED")
    rejected.code = 429
    generate_content = AsyncMock(side_effect=rejected)
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", AsyncMock())

    with pytest.raises(RuntimeError, match="rate limit or quota exceeded after retries"):
        await client.generate("system", "request")

    assert generate_content.await_count == client.MAX_TRANSIENT_RETRIES + 1


@pytest.mark.asyncio
async def test_explicit_gemini_unavailable_preserves_usage_after_retry(monkeypatch):
    from google.genai.errors import ServerError

    unavailable = ServerError(503, {"error": {"status": "UNAVAILABLE", "message": "Overloaded"}})
    response = SimpleNamespace(text='{"ok": true}', usage_metadata=SimpleNamespace(total_token_count=771))
    generate_content = AsyncMock(side_effect=[unavailable, response])
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", AsyncMock())

    result = await client.generate("system", "request", json_schema={"type": "object"})

    assert result.usage_available is True
    assert result.total_tokens == 771
    assert result.llm_calls == 2


@pytest.mark.asyncio
async def test_configured_fallback_after_gemini_unavailability(monkeypatch):
    from google.genai.errors import ServerError

    primary_error = ServerError(503, {"error": {"status": "UNAVAILABLE", "message": "Overloaded"}})
    response = SimpleNamespace(text='{"ok": true}', usage_metadata=SimpleNamespace(total_token_count=23))
    client = LLMClient(model_name="primary")
    primary_attempts = client.MAX_TRANSIENT_RETRIES + 1
    generate_content = AsyncMock(side_effect=[primary_error] * primary_attempts + [response])
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    monkeypatch.setattr("app.integrations.llm.settings.GEMINI_FALLBACK_MODEL", "fallback")
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", AsyncMock())

    result = await client.generate("system", "request", json_schema={"type": "object"})

    assert [call.kwargs["model"] for call in generate_content.await_args_list] == (
        ["primary"] * primary_attempts + ["fallback"]
    )
    assert result.model == "fallback"
    assert result.total_tokens == 23
    assert result.llm_calls == primary_attempts + 1
    assert result.usage_available


@pytest.mark.asyncio
async def test_generate_does_not_retry_permanent_provider_errors(monkeypatch):
    permanent = RuntimeError("400 INVALID_ARGUMENT")
    permanent.code = 400
    generate_content = AsyncMock(side_effect=permanent)
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    sleep = AsyncMock()
    monkeypatch.setattr("app.integrations.llm.asyncio.sleep", sleep)

    with pytest.raises(RuntimeError, match="Gemini request failed: 400"):
        await client.generate("system", "request")

    assert generate_content.await_count == 1
    sleep.assert_not_awaited()


@pytest.mark.asyncio
async def test_generate_retries_malformed_structured_output_once():
    malformed = SimpleNamespace(
        text='{"result":',
        usage_metadata=SimpleNamespace(prompt_token_count=4, candidates_token_count=1),
    )
    corrected = SimpleNamespace(
        text='{"result": "valid"}',
        usage_metadata=SimpleNamespace(prompt_token_count=6, candidates_token_count=2),
    )
    generate_content = AsyncMock(side_effect=[malformed, corrected])
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    result = await client.generate("system", "request", json_schema={"type": "object"})

    assert result.parsed_json == {"result": "valid"}
    assert result.llm_calls == 2
    assert result.total_tokens == 13
    assert "malformed or truncated" in generate_content.await_args_list[1].kwargs["contents"]


@pytest.mark.asyncio
async def test_generate_stops_after_one_malformed_output_correction():
    malformed = SimpleNamespace(text="not json", usage_metadata=None)
    generate_content = AsyncMock(return_value=malformed)
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    with pytest.raises(RuntimeError, match="after one correction request"):
        await client.generate("system", "request", json_schema={"type": "object"})

    assert generate_content.await_count == 2


@pytest.mark.asyncio
async def test_generate_repairs_structurally_invalid_json_once():
    first = SimpleNamespace(text='{"result": 3}', usage_metadata=None)
    fixed = SimpleNamespace(text='{"result": "ok"}', usage_metadata=None)
    generate_content = AsyncMock(side_effect=[first, fixed])
    client = LLMClient()
    client._client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    response = await client.generate(
        "system",
        "request",
        json_schema={
            "type": "object",
            "properties": {"result": {"type": "string"}},
            "required": ["result"],
        },
    )

    assert response.parsed_json == {"result": "ok"}
    assert response.usage_available is False
    assert "$.result must be string" in generate_content.await_args_list[1].kwargs["contents"]
