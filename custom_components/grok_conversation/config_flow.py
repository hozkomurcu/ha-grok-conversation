"""Config flow for the Grok Conversation Agent integration."""

from __future__ import annotations

import logging
from typing import Any

import openai
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import async_validate_api_key, is_invalid_auth_error
from .const import (
    CONF_API_KEY,
    CONF_MODEL,
    CONF_PROMPT,
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    DOMAIN,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class GrokConversationConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Grok Conversation Agent."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()

            try:
                await async_validate_api_key(self.hass, user_input[CONF_API_KEY])
            except openai.APIConnectionError:
                errors["base"] = "cannot_connect"
            except openai.APITimeoutError:
                errors["base"] = "cannot_connect"
            except openai.AuthenticationError:
                errors["base"] = "invalid_auth"
            except openai.PermissionDeniedError:
                errors["base"] = "invalid_auth"
            except openai.BadRequestError as err:
                errors["base"] = (
                    "invalid_auth" if is_invalid_auth_error(err) else "unknown"
                )
            except openai.OpenAIError as err:
                if is_invalid_auth_error(err):
                    errors["base"] = "invalid_auth"
                else:
                    _LOGGER.exception("Unexpected xAI API error during setup")
                    errors["base"] = "unknown"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception during setup")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title="Grok Conversation Agent",
                    data={CONF_API_KEY: user_input[CONF_API_KEY]},
                    options={
                        CONF_MODEL: DEFAULT_MODEL,
                        CONF_PROMPT: DEFAULT_PROMPT,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return GrokConversationOptionsFlow(config_entry)


class GrokConversationOptionsFlow(OptionsFlow):
    """Handle Grok Conversation Agent options."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize the options flow.

        Store the entry on ``self._config_entry``. Home Assistant 2024.5 does
        not provide ``self.config_entry`` on ``OptionsFlow``, while assigning
        ``self.config_entry`` is deprecated from 2024.12 and removed in 2025.12.
        """
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage model and prompt options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self._config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_MODEL,
                    default=options.get(CONF_MODEL, DEFAULT_MODEL),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(SUPPORTED_MODELS),
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Required(
                    CONF_PROMPT,
                    default=options.get(CONF_PROMPT, DEFAULT_PROMPT),
                ): TextSelector(TextSelectorConfig(multiline=True)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
