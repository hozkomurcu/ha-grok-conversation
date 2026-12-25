"""Config flow for the Grok Conversation Agent integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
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
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    async_create_client,
    async_validate_api_key,
    is_invalid_auth_error,
)
from .const import (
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
    MAX_MAX_HISTORY_MESSAGES,
    MAX_MAX_TOKENS,
    MAX_TEMPERATURE,
    MIN_MAX_HISTORY_MESSAGES,
    MIN_MAX_TOKENS,
    MIN_TEMPERATURE,
    SUPPORTED_MODELS,
    TEMPERATURE_STEP,
    VALIDATION_TIMEOUT,
)
from .llm import async_list_llm_apis, extract_model_ids, merge_model_ids

_LOGGER = logging.getLogger(__name__)


def _user_schema(defaults: Mapping[str, Any] | None = None) -> vol.Schema:
    """Return the setup schema, including an optional agent name."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
            vol.Required(CONF_API_KEY): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


def _api_key_schema() -> vol.Schema:
    """Return a schema that only asks for the xAI API key."""
    return vol.Schema(
        {
            vol.Required(CONF_API_KEY): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


def _default_options() -> dict[str, Any]:
    """Return the default options stored on a new config entry."""
    return {
        CONF_MODEL: DEFAULT_MODEL,
        CONF_PROMPT: DEFAULT_PROMPT,
        CONF_LLM_HASS_API: LLM_API_NONE,
        CONF_TEMPERATURE: DEFAULT_TEMPERATURE,
        CONF_MAX_TOKENS: DEFAULT_MAX_TOKENS,
        CONF_MAX_HISTORY_MESSAGES: DEFAULT_MAX_HISTORY_MESSAGES,
    }


def _agent_name(user_input: Mapping[str, Any]) -> str:
    """Return a non-empty agent name."""
    name = str(user_input.get(CONF_NAME) or DEFAULT_NAME).strip()
    return name or DEFAULT_NAME


class GrokConversationConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Grok Conversation Agent."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_key(user_input.get(CONF_API_KEY, ""))
            if not errors:
                return self.async_create_entry(
                    title=_agent_name(user_input),
                    data={CONF_API_KEY: user_input[CONF_API_KEY]},
                    options=_default_options(),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
            description_placeholders={"console_url": "https://console.x.ai"},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication after the stored API key is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a replacement xAI API key."""
        return await self._async_step_update_api_key(
            user_input, step_id="reauth_confirm", reason="reauth_successful"
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow the user to replace the xAI API key from the UI."""
        return await self._async_step_update_api_key(
            user_input, step_id="reconfigure", reason="reconfigure_successful"
        )

    async def _async_step_update_api_key(
        self,
        user_input: dict[str, Any] | None,
        *,
        step_id: str,
        reason: str,
    ) -> ConfigFlowResult:
        """Validate a new API key and reload the existing config entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_key(user_input.get(CONF_API_KEY, ""))
            if not errors:
                entry = self._async_get_target_entry(step_id)
                if entry is None:
                    return self.async_abort(reason="unknown")
                data = {**entry.data, CONF_API_KEY: user_input[CONF_API_KEY]}
                self.hass.config_entries.async_update_entry(entry, data=data)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason=reason)

        return self.async_show_form(
            step_id=step_id,
            data_schema=_api_key_schema(),
            errors=errors,
        )

    def _async_get_target_entry(self, step_id: str) -> ConfigEntry | None:
        """Return the config entry being reauthenticated or reconfigured."""
        getter_name = (
            "_get_reauth_entry" if step_id == "reauth_confirm" else "_get_reconfigure_entry"
        )
        getter = getattr(self, getter_name, None)
        if callable(getter):
            try:
                entry = getter()
            except Exception:  # pylint: disable=broad-except
                entry = None
            else:
                if entry is not None:
                    return entry

        entry_id = None
        context = getattr(self, "context", None)
        if isinstance(context, Mapping):
            entry_id = context.get("entry_id")
        if not entry_id:
            return None
        getter_entry = getattr(self.hass.config_entries, "async_get_entry", None)
        if callable(getter_entry):
            return getter_entry(entry_id)
        return None

    async def _async_validate_key(self, api_key: str) -> dict[str, str]:
        """Validate an API key and map failures onto config-flow errors."""
        try:
            await async_validate_api_key(self.hass, api_key)
        except openai.APIConnectionError:
            return {"base": "cannot_connect"}
        except openai.APITimeoutError:
            return {"base": "cannot_connect"}
        except openai.AuthenticationError:
            return {"base": "invalid_auth"}
        except openai.PermissionDeniedError:
            return {"base": "invalid_auth"}
        except openai.BadRequestError as err:
            return {"base": "invalid_auth" if is_invalid_auth_error(err) else "unknown"}
        except openai.OpenAIError as err:
            if is_invalid_auth_error(err):
                return {"base": "invalid_auth"}
            _LOGGER.exception("Unexpected xAI API error during setup")
            return {"base": "unknown"}
        except Exception:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected exception during setup")
            return {"base": "unknown"}
        return {}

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
        """Manage model, prompt, Assist, and generation options."""
        if user_input is not None:
            return self.async_create_entry(
                title="", data=_normalize_options(user_input)
            )

        options = self._config_entry.options
        model_ids = await self._async_model_ids()
        llm_apis = async_list_llm_apis(self.hass)
        current_api = str(options.get(CONF_LLM_HASS_API, LLM_API_NONE) or LLM_API_NONE)
        if current_api not in {api_id for api_id, _label in llm_apis}:
            llm_apis.append((current_api, current_api))

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_MODEL,
                    default=options.get(CONF_MODEL, DEFAULT_MODEL),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=model_ids,
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Required(
                    CONF_PROMPT,
                    default=options.get(CONF_PROMPT, DEFAULT_PROMPT),
                ): TextSelector(TextSelectorConfig(multiline=True)),
                vol.Required(
                    CONF_LLM_HASS_API,
                    default=current_api,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            {"value": api_id, "label": label}
                            for api_id, label in llm_apis
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_TEMPERATURE,
                    default=options.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_TEMPERATURE,
                        max=MAX_TEMPERATURE,
                        step=TEMPERATURE_STEP,
                        mode=NumberSelectorMode.SLIDER,
                    )
                ),
                vol.Required(
                    CONF_MAX_TOKENS,
                    default=options.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_MAX_TOKENS,
                        max=MAX_MAX_TOKENS,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_MAX_HISTORY_MESSAGES,
                    default=options.get(
                        CONF_MAX_HISTORY_MESSAGES, DEFAULT_MAX_HISTORY_MESSAGES
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_MAX_HISTORY_MESSAGES,
                        max=MAX_MAX_HISTORY_MESSAGES,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    async def _async_model_ids(self) -> list[str]:
        """Return selector model IDs, falling back to the static list."""
        current = str(self._config_entry.options.get(CONF_MODEL, DEFAULT_MODEL))
        discovered: list[str] = []
        try:
            discovered = await self._async_fetch_models()
        except Exception:  # pylint: disable=broad-except
            _LOGGER.debug("Falling back to the built-in xAI model list", exc_info=True)
        return merge_model_ids(SUPPORTED_MODELS, discovered, current)

    async def _async_fetch_models(self) -> list[str]:
        """Fetch live model IDs from xAI, using the loaded client when present."""
        client = None
        hass_data = getattr(self.hass, "data", {}) or {}
        domain_data = hass_data.get(DOMAIN, {})
        if isinstance(domain_data, dict):
            client = domain_data.get(self._config_entry.entry_id)

        if client is None:
            api_key = self._config_entry.data.get(CONF_API_KEY)
            if not api_key:
                return []
            client = await async_create_client(self.hass, api_key)

        result = await client.models.list(timeout=VALIDATION_TIMEOUT)
        return extract_model_ids(result)


def _normalize_options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Coerce option values to the types used by the conversation entity."""
    options = dict(user_input)
    options[CONF_TEMPERATURE] = float(
        options.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE)
    )
    options[CONF_MAX_TOKENS] = int(options.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS))
    options[CONF_MAX_HISTORY_MESSAGES] = int(
        options.get(CONF_MAX_HISTORY_MESSAGES, DEFAULT_MAX_HISTORY_MESSAGES)
    )
    api_id = str(options.get(CONF_LLM_HASS_API) or LLM_API_NONE)
    options[CONF_LLM_HASS_API] = api_id
    return options
