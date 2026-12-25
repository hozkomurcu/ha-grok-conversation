"""Tests for LLM API helpers, schema conversion, and the Assist tool loop."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol

from custom_components.grok_conversation.const import (
    CONF_LLM_HASS_API,
    CONF_MODEL,
    CONF_PROMPT,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    DOMAIN,
    ERROR_TOOL_LOOP,
    MAX_TOOL_ITERATIONS,
)
from custom_components.grok_conversation.conversation import GrokConversationEntity
from custom_components.grok_conversation.llm import (
    async_list_llm_apis,
    convert_schema_to_json,
    extract_model_ids,
    format_tools_for_openai,
    merge_model_ids,
    parse_tool_arguments,
    serialize_tool_result,
)
from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.llm import ToolResult


def test_convert_schema_handles_required_optional_and_validators() -> None:
    schema = vol.Schema(
        {
            vol.Required("name"): str,
            vol.Optional("count"): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
            vol.Optional("mode"): vol.In(["on", "off"]),
        }
    )
    converted = convert_schema_to_json(schema)
    assert converted["type"] == "object"
    assert converted["properties"]["name"] == {"type": "string"}
    assert converted["properties"]["count"]["type"] == "integer"
    assert converted["properties"]["count"]["minimum"] == 1
    assert converted["properties"]["mode"]["enum"] == ["on", "off"]
    assert converted["required"] == ["name"]


def test_convert_empty_schema() -> None:
    assert convert_schema_to_json(None) == {"type": "object", "properties": {}}
    assert convert_schema_to_json(vol.Schema({}))["properties"] == {}


def test_format_tools_for_openai() -> None:
    tool = SimpleNamespace(
        name="HassTurnOn",
        description="Turn on a device",
        parameters=vol.Schema({vol.Required("name"): str}),
    )
    llm_api = SimpleNamespace(tools=[tool], custom_serializer=None)
    formatted = format_tools_for_openai(llm_api)
    assert formatted[0]["type"] == "function"
    assert formatted[0]["function"]["name"] == "HassTurnOn"
    assert formatted[0]["function"]["parameters"]["required"] == ["name"]


def test_serialize_tool_result_supports_dict_and_tool_result() -> None:
    assert serialize_tool_result({"speech": "done"}) == {"speech": "done"}
    wrapped = serialize_tool_result(ToolResult(data={"ok": True}, error=False))
    assert wrapped == {"ok": True}
    failed = serialize_tool_result(ToolResult(data={"reason": "nope"}, error=True))
    assert failed["error"] is True
    assert failed["reason"] == "nope"


def test_parse_tool_arguments() -> None:
    assert parse_tool_arguments('{"name":"kitchen"}') == {"name": "kitchen"}
    assert parse_tool_arguments({"name": "kitchen"}) == {"name": "kitchen"}
    assert parse_tool_arguments("") == {}


def test_merge_and_extract_model_ids() -> None:
    merged = merge_model_ids(["grok-4.3"], ["grok-live", "grok-4.3"], "custom")
    assert merged == ["grok-4.3", "grok-live", "custom"]
    extracted = extract_model_ids(
        SimpleNamespace(data=[SimpleNamespace(id="a"), {"id": "b"}])
    )
    assert extracted == ["a", "b"]


def test_async_list_llm_apis_includes_none_and_assist(hass) -> None:
    options = async_list_llm_apis(hass)
    values = [item[0] for item in options]
    assert values[0] == "none"
    assert "assist" in values


def _tool_call(name: str = "HassTurnOn", arguments: str = '{"name":"kitchen"}'):
    return SimpleNamespace(
        id="call-1",
        type="function",
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def _completion_with_tools(tool_calls) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=None, tool_calls=tool_calls)
            )
        ]
    )


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=None))]
    )


@pytest.mark.asyncio
async def test_assist_tool_loop_executes_tools_and_returns_speech(hass) -> None:
    entry = ConfigEntry(
        data={"api_key": "k"},
        options={
            CONF_MODEL: DEFAULT_MODEL,
            CONF_PROMPT: DEFAULT_PROMPT,
            CONF_LLM_HASS_API: "assist",
        },
    )
    entity = GrokConversationEntity(hass, entry)
    entity.hass = hass
    assert entity._attr_supported_features == conversation.ConversationEntityFeature.CONTROL

    tool = SimpleNamespace(
        name="HassTurnOn",
        description="Turn on",
        parameters=vol.Schema({vol.Required("name"): str}),
    )
    llm_api = SimpleNamespace(
        api_prompt="You may control exposed devices.",
        tools=[tool],
        custom_serializer=None,
        async_call_tool=AsyncMock(return_value={"success": True}),
    )

    client = MagicMock()
    client.chat.completions.create = AsyncMock(
        side_effect=[
            _completion_with_tools([_tool_call()]),
            _completion("The kitchen lights are on."),
        ]
    )
    hass.data[DOMAIN] = {entry.entry_id: client}

    with patch(
        "custom_components.grok_conversation.conversation.async_get_llm_api",
        AsyncMock(return_value=llm_api),
    ):
        result = await entity.async_process(
            conversation.ConversationInput(
                text="turn on the kitchen lights", conversation_id="assist-1"
            )
        )

    assert result.response.speech == "The kitchen lights are on."
    llm_api.async_call_tool.assert_awaited()
    first_call = client.chat.completions.create.await_args_list[0].kwargs
    assert first_call["tools"][0]["function"]["name"] == "HassTurnOn"
    assert "You may control exposed devices." in first_call["messages"][0]["content"]
    second_messages = client.chat.completions.create.await_args_list[1].kwargs["messages"]
    assert second_messages[-1]["role"] == "tool"
    assert "success" in second_messages[-1]["content"]


@pytest.mark.asyncio
async def test_plain_chat_when_llm_api_disabled(hass) -> None:
    entry = ConfigEntry(
        data={"api_key": "k"},
        options={
            CONF_MODEL: DEFAULT_MODEL,
            CONF_PROMPT: DEFAULT_PROMPT,
            CONF_LLM_HASS_API: "none",
        },
    )
    entity = GrokConversationEntity(hass, entry)
    entity.hass = hass
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=_completion("hello"))
    hass.data[DOMAIN] = {entry.entry_id: client}

    with patch(
        "custom_components.grok_conversation.conversation.async_get_llm_api",
        AsyncMock(),
    ) as mock_get:
        result = await entity.async_process(
            conversation.ConversationInput(text="hi", conversation_id="plain")
        )

    assert result.response.speech == "hello"
    mock_get.assert_not_called()
    assert "tools" not in client.chat.completions.create.await_args.kwargs


@pytest.mark.asyncio
async def test_tool_loop_is_bounded(hass) -> None:
    entry = ConfigEntry(
        data={"api_key": "k"},
        options={
            CONF_MODEL: DEFAULT_MODEL,
            CONF_PROMPT: DEFAULT_PROMPT,
            CONF_LLM_HASS_API: "assist",
        },
    )
    entity = GrokConversationEntity(hass, entry)
    entity.hass = hass
    llm_api = SimpleNamespace(
        api_prompt="tools",
        tools=[],
        custom_serializer=None,
        async_call_tool=AsyncMock(return_value={"ok": True}),
    )
    client = MagicMock()
    client.chat.completions.create = AsyncMock(
        return_value=_completion_with_tools([_tool_call()])
    )
    hass.data[DOMAIN] = {entry.entry_id: client}

    with patch(
        "custom_components.grok_conversation.conversation.async_get_llm_api",
        AsyncMock(return_value=llm_api),
    ):
        result = await entity.async_process(
            conversation.ConversationInput(text="loop", conversation_id="loop")
        )

    assert result.response.speech == ERROR_TOOL_LOOP
    assert client.chat.completions.create.await_count == MAX_TOOL_ITERATIONS
