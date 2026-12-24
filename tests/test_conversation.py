"""Tests for conversation history and error handling."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import openai
import pytest

from custom_components.grok_conversation.const import (
    CONF_MODEL,
    CONF_PROMPT,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    DOMAIN,
    ERROR_AUTH,
    ERROR_RATE_LIMIT,
    MAX_CONVERSATIONS,
    MAX_HISTORY_MESSAGES,
)
from custom_components.grok_conversation.conversation import GrokConversationEntity
from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
    )


def _entity(hass, options: dict | None = None) -> GrokConversationEntity:
    entry = ConfigEntry(
        data={"api_key": "k"},
        options=options
        or {CONF_MODEL: DEFAULT_MODEL, CONF_PROMPT: DEFAULT_PROMPT},
    )
    entity = GrokConversationEntity(hass, entry)
    entity.hass = hass
    return entity


@pytest.mark.asyncio
async def test_process_sends_history_and_stores_last_ten_messages(hass) -> None:
    entity = _entity(hass)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(
        side_effect=[_completion(f"reply-{i}") for i in range(8)]
    )
    hass.data[DOMAIN] = {entity.entry.entry_id: client}

    conversation_id = "conv-1"
    for i in range(8):
        result = await entity.async_process(
            conversation.ConversationInput(
                text=f"hello-{i}", conversation_id=conversation_id
            )
        )
        assert result.response.speech == f"reply-{i}"
        assert result.conversation_id == conversation_id

    history = entity._history[conversation_id]
    assert len(history) == MAX_HISTORY_MESSAGES
    assert history[0]["content"] == "hello-3"
    assert history[-1]["content"] == "reply-7"

    last_call = client.chat.completions.create.await_args_list[-1]
    messages = last_call.kwargs["messages"]
    assert messages[0]["role"] == "system"
    # System prompt + last 10 stored messages + the new user message.
    assert len(messages) == 1 + MAX_HISTORY_MESSAGES + 1


@pytest.mark.asyncio
async def test_generates_conversation_id_when_missing(hass) -> None:
    entity = _entity(hass)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=_completion("hi"))
    hass.data[DOMAIN] = {entity.entry.entry_id: client}

    result = await entity.async_process(
        conversation.ConversationInput(text="hello", conversation_id=None)
    )
    assert result.conversation_id == "generated-conversation-id"


@pytest.mark.asyncio
async def test_auth_and_rate_limit_errors_return_speech(hass) -> None:
    entity = _entity(hass)
    client = MagicMock()
    hass.data[DOMAIN] = {entity.entry.entry_id: client}

    auth = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(auth, "Incorrect API key provided")
    auth.status_code = 400
    client.chat.completions.create = AsyncMock(side_effect=auth)
    result = await entity.async_process(
        conversation.ConversationInput(text="hello", conversation_id="c1")
    )
    assert result.response.speech == ERROR_AUTH
    assert "c1" not in entity._history

    limited = openai.RateLimitError.__new__(openai.RateLimitError)
    Exception.__init__(limited, "rate limited")
    limited.status_code = 429
    client.chat.completions.create = AsyncMock(side_effect=limited)
    result = await entity.async_process(
        conversation.ConversationInput(text="hello", conversation_id="c1")
    )
    assert result.response.speech == ERROR_RATE_LIMIT


@pytest.mark.asyncio
async def test_history_is_bounded_across_conversations(hass) -> None:
    entity = _entity(hass)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=_completion("ok"))
    hass.data[DOMAIN] = {entity.entry.entry_id: client}

    for i in range(MAX_CONVERSATIONS + 5):
        await entity.async_process(
            conversation.ConversationInput(text="hi", conversation_id=f"c-{i}")
        )

    assert len(entity._history) == MAX_CONVERSATIONS
    assert "c-0" not in entity._history
    assert f"c-{MAX_CONVERSATIONS + 4}" in entity._history


@pytest.mark.asyncio
async def test_agent_registers_and_unregisters(hass) -> None:
    entity = _entity(hass)
    await entity.async_added_to_hass()
    conversation.async_set_agent.assert_called()
    await entity.async_will_remove_from_hass()
    conversation.async_unset_agent.assert_called()
