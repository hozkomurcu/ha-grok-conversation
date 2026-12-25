"""Conversation support for the Grok Conversation Agent."""

from __future__ import annotations

import logging
from collections import OrderedDict
from typing import Any, Literal

import openai

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import ulid as ulid_util

from .api import (
    error_message_for_exception,
    extract_response_text,
    is_invalid_auth_error,
)
from .const import (
    CONF_LLM_HASS_API,
    CONF_MAX_HISTORY_MESSAGES,
    CONF_MAX_TOKENS,
    CONF_MODEL,
    CONF_PROMPT,
    CONF_TEMPERATURE,
    DEFAULT_MAX_HISTORY_MESSAGES,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT,
    DOMAIN,
    ERROR_EMPTY,
    ERROR_TOOL_LOOP,
    LLM_API_NONE,
    MAX_CONVERSATIONS,
    MAX_TOOL_ITERATIONS,
)
from .llm import (
    async_call_llm_tool,
    async_get_llm_api,
    build_tool_input,
    dump_tool_result,
    format_tools_for_openai,
    is_llm_api_enabled,
    parse_tool_arguments,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Grok conversation entity."""
    async_add_entities([GrokConversationEntity(hass, config_entry)])


class GrokConversationEntity(
    conversation.ConversationEntity, conversation.AbstractConversationAgent
):
    """Grok conversation agent."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the agent."""
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = entry.entry_id
        self._history: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
        if is_llm_api_enabled(self._llm_api_id()):
            feature = getattr(conversation, "ConversationEntityFeature", None)
            control = getattr(feature, "CONTROL", None) if feature is not None else None
            if control is not None:
                self._attr_supported_features = control

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Return a list of supported languages."""
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        """Register the agent when the entity is added."""
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the agent when the entity is removed."""
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def async_process(
        self, user_input: conversation.ConversationInput
    ) -> conversation.ConversationResult:
        """Process a sentence.

        ``async_process`` is overridden for Home Assistant 2024.5 through 2026.x.
        ``_async_handle_message`` did not exist before 2025.4.
        """
        conversation_id = user_input.conversation_id or ulid_util.ulid_now()
        language = user_input.language
        model = self.entry.options.get(CONF_MODEL, DEFAULT_MODEL)
        prompt = self._build_system_prompt(user_input)
        max_tokens = _as_int(
            self.entry.options.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS),
            DEFAULT_MAX_TOKENS,
        )
        temperature = _as_float(
            self.entry.options.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE),
            DEFAULT_TEMPERATURE,
        )

        llm_api = None
        tools: list[dict[str, Any]] | None = None
        api_id = self._llm_api_id()
        if is_llm_api_enabled(api_id):
            llm_api = await async_get_llm_api(self.hass, api_id, user_input)
            if llm_api is not None:
                api_prompt = getattr(llm_api, "api_prompt", None)
                if api_prompt:
                    prompt = f"{prompt}\n\n{api_prompt}"
                tools = format_tools_for_openai(llm_api) or None

        history = self._get_history(conversation_id)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": prompt},
            *history,
            {"role": "user", "content": user_input.text},
        ]

        client = self.hass.data[DOMAIN][self.entry.entry_id]
        response_text = ""

        try:
            for _iteration in range(MAX_TOOL_ITERATIONS):
                request: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "user": conversation_id,
                    "timeout": DEFAULT_TIMEOUT,
                }
                if tools:
                    request["tools"] = tools

                result = await client.chat.completions.create(**request)
                message = _first_message(result)
                tool_calls = list(getattr(message, "tool_calls", None) or [])

                if not tool_calls or llm_api is None:
                    response_text = extract_response_text(result)
                    break

                messages.append(_assistant_tool_call_message(message, tool_calls))
                for tool_call in tool_calls:
                    messages.append(
                        await self._async_execute_tool_call(llm_api, tool_call)
                    )
            else:
                return self._error_result(language, conversation_id, ERROR_TOOL_LOOP)
        except openai.OpenAIError as err:
            _LOGGER.error("Error talking to xAI: %s", err)
            if is_invalid_auth_error(err):
                self._async_start_reauth()
            return self._error_result(
                language, conversation_id, error_message_for_exception(err)
            )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected error talking to xAI")
            return self._error_result(
                language, conversation_id, error_message_for_exception(err)
            )

        if not response_text:
            return self._error_result(language, conversation_id, ERROR_EMPTY)

        history.append({"role": "user", "content": user_input.text})
        history.append({"role": "assistant", "content": response_text})
        self._store_history(conversation_id, history)

        intent_response = intent.IntentResponse(language=language)
        intent_response.async_set_speech(response_text)
        return conversation.ConversationResult(
            response=intent_response, conversation_id=conversation_id
        )

    async def _async_execute_tool_call(
        self, llm_api: Any, tool_call: Any
    ) -> dict[str, Any]:
        """Run one model-requested tool and format the tool result message."""
        function = getattr(tool_call, "function", None)
        tool_name = str(getattr(function, "name", "") or "")
        call_id = str(getattr(tool_call, "id", "") or tool_name)
        raw_arguments = getattr(function, "arguments", None)

        try:
            tool_args = parse_tool_arguments(raw_arguments)
        except (TypeError, ValueError) as err:
            payload = {"error": type(err).__name__, "error_text": str(err)}
        else:
            tool_input = build_tool_input(tool_name, tool_args, call_id)
            payload = await async_call_llm_tool(llm_api, tool_input)

        return {
            "role": "tool",
            "tool_call_id": call_id,
            "content": dump_tool_result(payload),
        }

    def _build_system_prompt(self, user_input: conversation.ConversationInput) -> str:
        """Return the configured prompt plus any pipeline extra instructions."""
        prompt = str(self.entry.options.get(CONF_PROMPT, DEFAULT_PROMPT))
        extra = getattr(user_input, "extra_system_prompt", None)
        if extra:
            prompt = f"{prompt}\n\n{extra}"
        return prompt

    def _llm_api_id(self) -> str:
        """Return the configured LLM API id, defaulting to no device control."""
        api_id = self.entry.options.get(CONF_LLM_HASS_API, LLM_API_NONE)
        return str(api_id or LLM_API_NONE)

    def _max_history_messages(self) -> int:
        """Return the configured history size, allowing 0 to disable memory."""
        return max(
            0,
            _as_int(
                self.entry.options.get(
                    CONF_MAX_HISTORY_MESSAGES, DEFAULT_MAX_HISTORY_MESSAGES
                ),
                DEFAULT_MAX_HISTORY_MESSAGES,
            ),
        )

    def _get_history(self, conversation_id: str) -> list[dict[str, Any]]:
        """Return a copy of the stored history for a conversation."""
        if self._max_history_messages() <= 0:
            return []
        history = self._history.get(conversation_id)
        if history is None:
            return []
        self._history.move_to_end(conversation_id)
        return list(history)

    def _store_history(
        self, conversation_id: str, history: list[dict[str, Any]]
    ) -> None:
        """Store truncated history and enforce the conversation bound."""
        max_messages = self._max_history_messages()
        if max_messages <= 0:
            self._history.pop(conversation_id, None)
            return
        self._history[conversation_id] = history[-max_messages:]
        self._history.move_to_end(conversation_id)
        while len(self._history) > MAX_CONVERSATIONS:
            self._history.popitem(last=False)

    def _async_start_reauth(self) -> None:
        """Start a reauth flow when Home Assistant supports it."""
        starter = getattr(self.entry, "async_start_reauth", None)
        if callable(starter):
            starter(self.hass)

    def _error_result(
        self, language: str, conversation_id: str, message: str
    ) -> conversation.ConversationResult:
        """Return a spoken error response without raising."""
        intent_response = intent.IntentResponse(language=language)
        intent_response.async_set_speech(message)
        return conversation.ConversationResult(
            response=intent_response, conversation_id=conversation_id
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra state attributes."""
        return {
            "model": self.entry.options.get(CONF_MODEL, DEFAULT_MODEL),
            "llm_hass_api": self._llm_api_id(),
        }


def _first_message(result: Any) -> Any:
    """Return the first choice message from a chat completion."""
    choices = getattr(result, "choices", None) or []
    if not choices:
        return None
    return getattr(choices[0], "message", None)


def _assistant_tool_call_message(
    message: Any, tool_calls: list[Any]
) -> dict[str, Any]:
    """Convert an assistant tool-call message into a Chat Completions payload."""
    serialized_calls: list[dict[str, Any]] = []
    for tool_call in tool_calls:
        function = getattr(tool_call, "function", None)
        serialized_calls.append(
            {
                "id": str(getattr(tool_call, "id", "") or ""),
                "type": str(getattr(tool_call, "type", None) or "function"),
                "function": {
                    "name": str(getattr(function, "name", "") or ""),
                    "arguments": _tool_arguments_as_string(
                        getattr(function, "arguments", None)
                    ),
                },
            }
        )
    return {
        "role": "assistant",
        "content": getattr(message, "content", None),
        "tool_calls": serialized_calls,
    }


def _tool_arguments_as_string(arguments: Any) -> str:
    """Return tool-call arguments as the JSON string xAI expects."""
    if arguments is None:
        return "{}"
    if isinstance(arguments, str):
        return arguments
    return dump_tool_result(arguments if isinstance(arguments, dict) else {"value": arguments})


def _as_int(value: Any, default: int) -> int:
    """Coerce an option value to int."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    """Coerce an option value to float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
