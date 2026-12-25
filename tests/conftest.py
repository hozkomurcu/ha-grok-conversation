"""Pytest fixtures that stub Home Assistant modules for unit tests."""

from __future__ import annotations

import sys
import types
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest


def _module(name: str) -> types.ModuleType:
    module = types.ModuleType(name)
    sys.modules[name] = module
    return module


def _install_homeassistant_stubs() -> None:
    """Install a minimal Home Assistant stand-in so the integration can import."""
    if "homeassistant" in sys.modules and getattr(
        sys.modules["homeassistant"], "_grok_stub", False
    ):
        return

    ha = _module("homeassistant")
    ha._grok_stub = True  # type: ignore[attr-defined]

    const = _module("homeassistant.const")
    const.MATCH_ALL = "*"
    const.Platform = types.SimpleNamespace(CONVERSATION="conversation")

    core = _module("homeassistant.core")

    class HomeAssistant:  # noqa: D401 - stub
        """Stub Home Assistant instance."""

        def __init__(self) -> None:
            self.data: dict[str, Any] = {}
            self.config_entries = MagicMock()

    core.HomeAssistant = HomeAssistant
    core.callback = lambda func: func

    exceptions = _module("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        """Stub base error."""

    class ConfigEntryAuthFailed(HomeAssistantError):
        """Stub auth failure."""

    class ConfigEntryNotReady(HomeAssistantError):
        """Stub not-ready failure."""

    exceptions.HomeAssistantError = HomeAssistantError
    exceptions.ConfigEntryAuthFailed = ConfigEntryAuthFailed
    exceptions.ConfigEntryNotReady = ConfigEntryNotReady

    config_entries = _module("homeassistant.config_entries")

    class ConfigEntry:  # noqa: D401 - stub
        """Stub config entry."""

        def __init__(
            self,
            *,
            entry_id: str = "entry-1",
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
            title: str = "Grok Conversation Agent",
        ) -> None:
            self.entry_id = entry_id
            self.data = data or {}
            self.options = options or {}
            self.title = title
            self._unload_callbacks: list[Callable[[], None]] = []
            self.reauth_started = False

        def add_update_listener(self, listener: Callable[..., Any]) -> Callable[[], None]:
            def _unsub() -> None:
                return None

            return _unsub

        def async_on_unload(self, func: Callable[[], None]) -> None:
            self._unload_callbacks.append(func)

        def async_start_reauth(self, hass: Any) -> None:
            self.reauth_started = True

    class ConfigFlow:
        """Stub config flow."""

        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            super().__init_subclass__(**kwargs)
            cls.DOMAIN = domain

        def __init__(self) -> None:
            self.hass = HomeAssistant()
            self.unique_id = None
            self.context: dict[str, Any] = {}

        async def async_set_unique_id(self, unique_id: str) -> None:
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            return None

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

        def async_abort(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "abort", **kwargs}

    class OptionsFlow:
        """Stub options flow."""

        def __init__(self) -> None:
            self.hass = HomeAssistant()

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

    config_entries.ConfigEntry = ConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.ConfigFlowResult = dict
    config_entries.OptionsFlow = OptionsFlow

    helpers = _module("homeassistant.helpers")
    intent = _module("homeassistant.helpers.intent")

    class IntentResponse:
        """Stub intent response."""

        def __init__(self, language: str) -> None:
            self.language = language
            self.speech: str | None = None
            self.error: str | None = None

        def async_set_speech(self, speech: str) -> None:
            self.speech = speech

        def async_set_error(self, code: Any, message: str) -> None:
            self.error = message

    intent.IntentResponse = IntentResponse
    helpers.intent = intent

    llm = _module("homeassistant.helpers.llm")

    @dataclass(slots=True)
    class LLMContext:
        platform: str
        context: Any
        language: str | None
        assistant: str | None
        device_id: str | None
        user_prompt: str | None = None
        agent_id: str | None = None

    @dataclass(slots=True)
    class ToolInput:
        tool_name: str
        tool_args: dict[str, Any]
        id: str = ""

    @dataclass
    class ToolResult:
        data: dict[str, Any]
        error: bool = False

    class Tool:
        name: str
        description: str | None = None
        parameters: Any = None

    llm.LLM_API_ASSIST = "assist"
    llm.LLMContext = LLMContext
    llm.ToolInput = ToolInput
    llm.ToolResult = ToolResult
    llm.Tool = Tool
    llm.async_get_apis = MagicMock(
        return_value=[types.SimpleNamespace(id="assist", name="Assist")]
    )
    llm.async_get_api = AsyncMock()
    helpers.llm = llm

    selector = _module("homeassistant.helpers.selector")

    class _Selector:
        def __init__(self, config: Any = None) -> None:
            self.config = config

        def __call__(self, value: Any) -> Any:
            return value

    selector.SelectSelector = _Selector
    selector.SelectSelectorConfig = dict
    selector.SelectSelectorMode = types.SimpleNamespace(DROPDOWN="dropdown")
    selector.TextSelector = _Selector
    selector.TextSelectorConfig = dict
    selector.TextSelectorType = types.SimpleNamespace(
        PASSWORD="password", TEXT="text"
    )
    selector.NumberSelector = _Selector
    selector.NumberSelectorConfig = dict
    selector.NumberSelectorMode = types.SimpleNamespace(SLIDER="slider", BOX="box")
    helpers.selector = selector

    entity_platform = _module("homeassistant.helpers.entity_platform")
    entity_platform.AddEntitiesCallback = Callable
    helpers.entity_platform = entity_platform

    util = _module("homeassistant.util")
    ulid = _module("homeassistant.util.ulid")
    ulid.ulid_now = lambda: "generated-conversation-id"
    util.ulid = ulid

    components = _module("homeassistant.components")
    conversation = _module("homeassistant.components.conversation")

    @dataclass
    class ConversationInput:
        text: str
        context: Any = None
        conversation_id: str | None = None
        device_id: str | None = None
        language: str = "en"
        agent_id: str = "conversation.grok"
        extra_system_prompt: str | None = None

    @dataclass
    class ConversationResult:
        response: Any
        conversation_id: str | None = None
        continue_conversation: bool = False

    class ConversationEntity:
        hass: Any = None

        async def async_added_to_hass(self) -> None:
            return None

        async def async_will_remove_from_hass(self) -> None:
            return None

    class AbstractConversationAgent:
        """Stub abstract agent."""

    conversation.ConversationInput = ConversationInput
    conversation.ConversationResult = ConversationResult
    conversation.ConversationEntity = ConversationEntity
    conversation.AbstractConversationAgent = AbstractConversationAgent
    conversation.ConversationEntityFeature = types.SimpleNamespace(CONTROL=1)
    conversation.DOMAIN = "conversation"
    conversation.async_set_agent = MagicMock()
    conversation.async_unset_agent = MagicMock()
    components.conversation = conversation

    voluptuous = sys.modules.get("voluptuous")
    if voluptuous is None:
        try:
            import voluptuous as vol  # noqa: F401
        except ImportError:
            vol = _module("voluptuous")

            class Schema:
                def __init__(self, schema: Any) -> None:
                    self.schema = schema

            def Required(key: Any, default: Any = None) -> Any:
                return key

            vol.Schema = Schema
            vol.Required = Required


_install_homeassistant_stubs()


@pytest.fixture
def hass() -> Any:
    from homeassistant.core import HomeAssistant

    instance = HomeAssistant()
    instance.config_entries.async_forward_entry_setups = AsyncMock()
    instance.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    instance.config_entries.async_reload = AsyncMock()
    instance.config_entries.async_update_entry = MagicMock()
    instance.config_entries.async_get_entry = MagicMock(return_value=None)
    instance.async_add_executor_job = AsyncMock(side_effect=lambda func, *args: func(*args))
    return instance
