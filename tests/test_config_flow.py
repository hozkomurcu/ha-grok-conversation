"""Tests for config and options flows."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import openai
import pytest

from custom_components.grok_conversation.config_flow import (
    GrokConversationConfigFlow,
    GrokConversationOptionsFlow,
)
from custom_components.grok_conversation.const import (
    CONF_API_KEY,
    CONF_MODEL,
    CONF_PROMPT,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    SUPPORTED_MODELS,
)
from homeassistant.config_entries import ConfigEntry


def _bad_request(message: str) -> openai.BadRequestError:
    err = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(err, message)
    err.status_code = 400
    return err


@pytest.mark.asyncio
async def test_user_step_shows_form(hass) -> None:
    flow = GrokConversationConfigFlow()
    flow.hass = hass
    result = await flow.async_step_user()
    assert result["type"] == "form"
    assert result["step_id"] == "user"


@pytest.mark.asyncio
async def test_user_step_creates_entry_on_success(hass) -> None:
    flow = GrokConversationConfigFlow()
    flow.hass = hass
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "good-key"})
    assert result["type"] == "create_entry"
    assert result["data"][CONF_API_KEY] == "good-key"
    assert result["options"][CONF_MODEL] == DEFAULT_MODEL
    assert result["options"][CONF_PROMPT] == DEFAULT_PROMPT


@pytest.mark.asyncio
async def test_user_step_maps_invalid_auth_errors(hass) -> None:
    flow = GrokConversationConfigFlow()
    flow.hass = hass

    auth = openai.AuthenticationError.__new__(openai.AuthenticationError)
    Exception.__init__(auth, "unauthorized")
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(side_effect=auth),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "bad"})
    assert result["errors"]["base"] == "invalid_auth"

    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(side_effect=_bad_request("Incorrect API key provided")),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "bad"})
    assert result["errors"]["base"] == "invalid_auth"


@pytest.mark.asyncio
async def test_user_step_maps_connection_and_unknown_errors(hass) -> None:
    flow = GrokConversationConfigFlow()
    flow.hass = hass

    connect = openai.APIConnectionError.__new__(openai.APIConnectionError)
    Exception.__init__(connect, "offline")
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(side_effect=connect),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "key"})
    assert result["errors"]["base"] == "cannot_connect"

    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "key"})
    assert result["errors"]["base"] == "unknown"


@pytest.mark.asyncio
async def test_options_flow_uses_private_config_entry() -> None:
    entry = ConfigEntry(
        options={CONF_MODEL: "grok-4.7", CONF_PROMPT: "Be brief."}
    )
    flow = GrokConversationOptionsFlow(entry)
    assert flow._config_entry is entry
    assert not hasattr(flow, "config_entry") or flow.__dict__.get("config_entry") is None

    result = await flow.async_step_init()
    assert result["type"] == "form"
    schema = result["data_schema"].schema
    model_selector = schema[CONF_MODEL]
    assert model_selector.config["custom_value"] is True
    assert list(model_selector.config["options"]) == list(SUPPORTED_MODELS)

    saved = await flow.async_step_init(
        {CONF_MODEL: "my-custom-model", CONF_PROMPT: "Stay witty."}
    )
    assert saved["data"][CONF_MODEL] == "my-custom-model"
