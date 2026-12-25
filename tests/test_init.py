"""Tests for integration setup and unload."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import openai
import pytest

from custom_components.grok_conversation import async_setup_entry, async_unload_entry
from custom_components.grok_conversation.const import CONF_API_KEY, DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady


@pytest.mark.asyncio
async def test_setup_stores_client_in_hass_data(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "good-key"})
    client = MagicMock()
    client.models.list = AsyncMock(return_value=[])

    with patch(
        "custom_components.grok_conversation.async_create_client",
        AsyncMock(return_value=client),
    ):
        assert await async_setup_entry(hass, entry) is True

    assert hass.data[DOMAIN][entry.entry_id] is client
    hass.config_entries.async_forward_entry_setups.assert_awaited()


@pytest.mark.asyncio
async def test_setup_raises_auth_failed_for_bad_key(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "bad-key"})
    client = MagicMock()
    err = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(err, "Incorrect API key provided")
    err.status_code = 400
    client.models.list = AsyncMock(side_effect=err)

    with patch(
        "custom_components.grok_conversation.async_create_client",
        AsyncMock(return_value=client),
    ):
        with pytest.raises(ConfigEntryAuthFailed):
            await async_setup_entry(hass, entry)


@pytest.mark.asyncio
async def test_setup_raises_not_ready_for_connection_error(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "key"})
    client = MagicMock()
    err = openai.APIConnectionError.__new__(openai.APIConnectionError)
    Exception.__init__(err, "offline")
    client.models.list = AsyncMock(side_effect=err)

    with patch(
        "custom_components.grok_conversation.async_create_client",
        AsyncMock(return_value=client),
    ):
        with pytest.raises(ConfigEntryNotReady):
            await async_setup_entry(hass, entry)


@pytest.mark.asyncio
async def test_setup_keeps_clients_separate_for_multiple_entries(hass) -> None:
    first = ConfigEntry(entry_id="entry-a", data={CONF_API_KEY: "key-a"})
    second = ConfigEntry(entry_id="entry-b", data={CONF_API_KEY: "key-b"})
    client_a = MagicMock()
    client_a.models.list = AsyncMock(return_value=[])
    client_b = MagicMock()
    client_b.models.list = AsyncMock(return_value=[])

    with patch(
        "custom_components.grok_conversation.async_create_client",
        AsyncMock(side_effect=[client_a, client_b]),
    ):
        assert await async_setup_entry(hass, first) is True
        assert await async_setup_entry(hass, second) is True

    assert hass.data[DOMAIN]["entry-a"] is client_a
    assert hass.data[DOMAIN]["entry-b"] is client_b


@pytest.mark.asyncio
async def test_unload_removes_client(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "key"})
    hass.data[DOMAIN] = {entry.entry_id: object()}
    assert await async_unload_entry(hass, entry) is True
    assert entry.entry_id not in hass.data[DOMAIN]
