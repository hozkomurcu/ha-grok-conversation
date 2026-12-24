"""The Grok Conversation Agent integration."""

from __future__ import annotations

import logging

import openai

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .api import async_create_client, is_invalid_auth_error
from .const import CONF_API_KEY, DOMAIN, VALIDATION_TIMEOUT

_LOGGER = logging.getLogger(__name__)

PLATFORMS: tuple[Platform, ...] = (Platform.CONVERSATION,)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Grok Conversation Agent from a config entry."""
    client = await async_create_client(hass, entry.data[CONF_API_KEY])

    try:
        await client.models.list(timeout=VALIDATION_TIMEOUT)
    except openai.OpenAIError as err:
        if is_invalid_auth_error(err):
            raise ConfigEntryAuthFailed("Invalid xAI API key") from err
        raise ConfigEntryNotReady(f"Unable to connect to the xAI API: {err}") from err

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = client

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Grok Conversation Agent config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
