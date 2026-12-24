"""Conversation support for the Grok Conversation Agent."""

from __future__ import annotations

from collections import OrderedDict
import logging
from typing import Any, Literal

import openai

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import ulid as ulid_util

from .api import error_message_for_exception, extract_response_text
from .const import (
    CONF_MODEL,
    CONF_PROMPT,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT,
    DOMAIN,
    ERROR_EMPTY,
    MAX_CONVERSATIONS,
    MAX_HISTORY_MESSAGES,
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
        self._history: OrderedDict[str, list[dict[str, str]]] = OrderedDict()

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
        prompt = self.entry.options.get(CONF_PROMPT, DEFAULT_PROMPT)

        history = self._get_history(conversation_id)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": prompt},
            *history,
            {"role": "user", "content": user_input.text},
        ]

        client = self.hass.data[DOMAIN][self.entry.entry_id]

        try:
            result = await client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=DEFAULT_MAX_TOKENS,
                temperature=DEFAULT_TEMPERATURE,
                user=conversation_id,
                timeout=DEFAULT_TIMEOUT,
            )
        except openai.OpenAIError as err:
            _LOGGER.error("Error talking to xAI: %s", err)
            return self._error_result(
                language, conversation_id, error_message_for_exception(err)
            )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected error talking to xAI")
            return self._error_result(
                language, conversation_id, error_message_for_exception(err)
            )

        response_text = extract_response_text(result)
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

    def _get_history(self, conversation_id: str) -> list[dict[str, str]]:
        """Return a copy of the stored history for a conversation."""
        history = self._history.get(conversation_id)
        if history is None:
            return []
        self._history.move_to_end(conversation_id)
        return list(history)

    def _store_history(
        self, conversation_id: str, history: list[dict[str, str]]
    ) -> None:
        """Store truncated history and enforce the conversation bound."""
        self._history[conversation_id] = history[-MAX_HISTORY_MESSAGES:]
        self._history.move_to_end(conversation_id)
        while len(self._history) > MAX_CONVERSATIONS:
            self._history.popitem(last=False)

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
        }
