"""Tests for config, options, reauth, and reconfigure flows."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import openai
import pytest

from custom_components.grok_conversation.config_flow import (
    GrokConversationConfigFlow,
    GrokConversationOptionsFlow,
)
from custom_components.grok_conversation.const import (
    CONF_API_KEY,
    CONF_LLM_HASS_API,
    CONF_MAX_HISTORY_MESSAGES,
    CONF_MAX_TOKENS,
    CONF_MODEL,
    CONF_NAME,
    CONF_PROMPT,
    CONF_TEMPERATURE,
    DEFAULT_MAX_HISTORY_MESSAGES,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_NAME,
    DEFAULT_PROMPT,
    DEFAULT_TEMPERATURE,
    DOMAIN,
    LLM_API_NONE,
    SUPPORTED_MODELS,
)
from homeassistant.config_entries import ConfigEntry


def _schema_field(schema, name: str):
    mapping = schema.schema if hasattr(schema, "schema") else schema
    for key, value in mapping.items():
        if getattr(key, "schema", key) == name:
            return value
    raise KeyError(name)


def _bad_request(message: str) -> openai.BadRequestError:
    err = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(err, message)
    err.status_code = 400
    return err


def _flow(hass) -> GrokConversationConfigFlow:
    flow = GrokConversationConfigFlow()
    flow.hass = hass
    return flow


@pytest.mark.asyncio
async def test_user_step_shows_form(hass) -> None:
    flow = _flow(hass)
    result = await flow.async_step_user()
    assert result["type"] == "form"
    assert result["step_id"] == "user"
    assert result["description_placeholders"]["console_url"] == "https://console.x.ai"


@pytest.mark.asyncio
async def test_user_step_creates_entry_on_success(hass) -> None:
    flow = _flow(hass)
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        result = await flow.async_step_user({CONF_API_KEY: "good-key"})
    assert result["type"] == "create_entry"
    assert result["title"] == DEFAULT_NAME
    assert result["data"][CONF_API_KEY] == "good-key"
    assert result["options"][CONF_MODEL] == DEFAULT_MODEL
    assert result["options"][CONF_PROMPT] == DEFAULT_PROMPT
    assert result["options"][CONF_TEMPERATURE] == DEFAULT_TEMPERATURE
    assert result["options"][CONF_MAX_TOKENS] == DEFAULT_MAX_TOKENS
    assert result["options"][CONF_MAX_HISTORY_MESSAGES] == DEFAULT_MAX_HISTORY_MESSAGES
    assert result["options"][CONF_LLM_HASS_API] == LLM_API_NONE
    assert flow.unique_id is None


@pytest.mark.asyncio
async def test_user_step_accepts_custom_agent_name(hass) -> None:
    flow = _flow(hass)
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        result = await flow.async_step_user(
            {CONF_API_KEY: "good-key", CONF_NAME: "Kitchen Grok"}
        )
    assert result["title"] == "Kitchen Grok"


@pytest.mark.asyncio
async def test_multiple_agents_can_be_created_without_unique_id_lock(hass) -> None:
    first = _flow(hass)
    second = _flow(hass)
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        one = await first.async_step_user(
            {CONF_API_KEY: "key-1", CONF_NAME: "Living room"}
        )
        two = await second.async_step_user(
            {CONF_API_KEY: "key-2", CONF_NAME: "Office"}
        )
    assert one["title"] == "Living room"
    assert two["title"] == "Office"
    assert first.unique_id is None
    assert second.unique_id is None


@pytest.mark.asyncio
async def test_user_step_maps_invalid_auth_errors(hass) -> None:
    flow = _flow(hass)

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
    flow = _flow(hass)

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
async def test_reauth_updates_api_key_and_reloads(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "old-key"})
    hass.config_entries.async_get_entry.return_value = entry
    flow = _flow(hass)
    flow.context = {"entry_id": entry.entry_id}

    shown = await flow.async_step_reauth(entry.data)
    assert shown["type"] == "form"
    assert shown["step_id"] == "reauth_confirm"

    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        result = await flow.async_step_reauth_confirm({CONF_API_KEY: "new-key"})

    assert result["type"] == "abort"
    assert result["reason"] == "reauth_successful"
    hass.config_entries.async_update_entry.assert_called_once()
    updated = hass.config_entries.async_update_entry.call_args
    assert updated.args[0] is entry
    assert updated.kwargs["data"][CONF_API_KEY] == "new-key"
    hass.config_entries.async_reload.assert_awaited_once_with(entry.entry_id)


@pytest.mark.asyncio
async def test_reauth_keeps_form_on_invalid_key(hass) -> None:
    flow = _flow(hass)
    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(side_effect=_bad_request("Incorrect API key provided")),
    ):
        result = await flow.async_step_reauth_confirm({CONF_API_KEY: "bad"})
    assert result["type"] == "form"
    assert result["errors"]["base"] == "invalid_auth"


@pytest.mark.asyncio
async def test_reconfigure_updates_api_key_and_reloads(hass) -> None:
    entry = ConfigEntry(data={CONF_API_KEY: "old-key", "other": "keep"})
    hass.config_entries.async_get_entry.return_value = entry
    flow = _flow(hass)
    flow.context = {"entry_id": entry.entry_id}

    shown = await flow.async_step_reconfigure()
    assert shown["type"] == "form"
    assert shown["step_id"] == "reconfigure"

    with patch(
        "custom_components.grok_conversation.config_flow.async_validate_api_key",
        AsyncMock(),
    ):
        result = await flow.async_step_reconfigure({CONF_API_KEY: "rotated-key"})

    assert result["reason"] == "reconfigure_successful"
    updated = hass.config_entries.async_update_entry.call_args
    assert updated.kwargs["data"][CONF_API_KEY] == "rotated-key"
    assert updated.kwargs["data"]["other"] == "keep"
    hass.config_entries.async_reload.assert_awaited_once_with(entry.entry_id)


@pytest.mark.asyncio
async def test_options_flow_uses_private_config_entry(hass) -> None:
    entry = ConfigEntry(
        data={CONF_API_KEY: "k"},
        options={CONF_MODEL: "grok-4.7", CONF_PROMPT: "Be brief."},
    )
    flow = GrokConversationOptionsFlow(entry)
    flow.hass = hass
    hass.data[DOMAIN] = {}
    assert flow._config_entry is entry
    assert not hasattr(flow, "config_entry") or flow.__dict__.get("config_entry") is None

    with patch(
        "custom_components.grok_conversation.config_flow.async_create_client",
        AsyncMock(side_effect=RuntimeError("offline")),
    ):
        result = await flow.async_step_init()
    assert result["type"] == "form"
    schema = result["data_schema"]
    model_selector = _schema_field(schema, CONF_MODEL)
    assert model_selector.config["custom_value"] is True
    assert list(model_selector.config["options"])[: len(SUPPORTED_MODELS)] == list(
        SUPPORTED_MODELS
    )
    assert _schema_field(schema, CONF_TEMPERATURE) is not None
    assert _schema_field(schema, CONF_MAX_TOKENS) is not None
    assert _schema_field(schema, CONF_MAX_HISTORY_MESSAGES) is not None
    assert _schema_field(schema, CONF_LLM_HASS_API) is not None

    saved = await flow.async_step_init(
        {
            CONF_MODEL: "my-custom-model",
            CONF_PROMPT: "Stay witty.",
            CONF_LLM_HASS_API: "assist",
            CONF_TEMPERATURE: 0.2,
            CONF_MAX_TOKENS: 256,
            CONF_MAX_HISTORY_MESSAGES: 0,
        }
    )
    assert saved["data"][CONF_MODEL] == "my-custom-model"
    assert saved["data"][CONF_MAX_HISTORY_MESSAGES] == 0
    assert saved["data"][CONF_LLM_HASS_API] == "assist"


@pytest.mark.asyncio
async def test_options_flow_merges_dynamic_models(hass) -> None:
    entry = ConfigEntry(
        entry_id="entry-models",
        data={CONF_API_KEY: "k"},
        options={CONF_MODEL: DEFAULT_MODEL, CONF_PROMPT: DEFAULT_PROMPT},
    )
    client = MagicMock()
    client.models.list = AsyncMock(
        return_value=SimpleNamespace(
            data=[
                SimpleNamespace(id="grok-4.3"),
                SimpleNamespace(id="grok-live-preview"),
            ]
        )
    )
    hass.data[DOMAIN] = {entry.entry_id: client}
    flow = GrokConversationOptionsFlow(entry)
    flow.hass = hass

    result = await flow.async_step_init()
    options = _schema_field(result["data_schema"], CONF_MODEL).config["options"]
    assert "grok-live-preview" in options
    assert "grok-4.3" in options
    client.models.list.assert_awaited()


@pytest.mark.asyncio
async def test_options_flow_falls_back_when_model_list_fails(hass) -> None:
    entry = ConfigEntry(
        data={CONF_API_KEY: "k"},
        options={CONF_MODEL: "custom-kept", CONF_PROMPT: DEFAULT_PROMPT},
    )
    client = MagicMock()
    client.models.list = AsyncMock(side_effect=TimeoutError("slow"))
    hass.data[DOMAIN] = {entry.entry_id: client}
    flow = GrokConversationOptionsFlow(entry)
    flow.hass = hass

    result = await flow.async_step_init()
    options = _schema_field(result["data_schema"], CONF_MODEL).config["options"]
    assert options[: len(SUPPORTED_MODELS)] == list(SUPPORTED_MODELS)
    assert "custom-kept" in options
