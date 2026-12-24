"""xAI API helpers for the Grok Conversation Agent integration."""

from __future__ import annotations

import logging
from typing import Any

import openai
from openai import AsyncOpenAI

from homeassistant.core import HomeAssistant

from .const import VALIDATION_TIMEOUT, XAI_BASE_URL

_LOGGER = logging.getLogger(__name__)

_INVALID_KEY_MARKERS = (
    "incorrect api key",
    "invalid api key",
    "invalid_api_key",
    "api key provided",
    "unauthorized",
    "authentication",
)


def create_async_client(api_key: str) -> AsyncOpenAI:
    """Create an AsyncOpenAI client pointed at the xAI API.

    Instantiating the OpenAI SDK loads SSL certificates and other blocking
    resources, so callers must run this in an executor.
    """
    client = AsyncOpenAI(api_key=api_key, base_url=XAI_BASE_URL)
    # Cache platform headers that the SDK attaches to every request.
    _ = client.platform_headers
    return client


async def async_create_client(hass: HomeAssistant, api_key: str) -> AsyncOpenAI:
    """Create an AsyncOpenAI client without blocking the event loop."""
    return await hass.async_add_executor_job(create_async_client, api_key)


def is_invalid_auth_error(err: BaseException) -> bool:
    """Return True when the error indicates a rejected xAI API key.

    xAI's OpenAI-compatible API may reject a bad key with HTTP 400
    (``BadRequestError``, "Incorrect API key provided") as well as the more
    typical 401/403 responses.
    """
    if isinstance(err, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return True

    status_code = getattr(err, "status_code", None)
    if status_code in (401, 403):
        return True

    if isinstance(err, openai.BadRequestError) or status_code == 400:
        message = str(err).lower()
        return any(marker in message for marker in _INVALID_KEY_MARKERS)

    return False


async def async_validate_api_key(hass: HomeAssistant, api_key: str) -> None:
    """Validate an xAI API key with a lightweight models.list() call."""
    client = await async_create_client(hass, api_key)
    await client.models.list(timeout=VALIDATION_TIMEOUT)


def error_message_for_exception(err: BaseException) -> str:
    """Map an API exception to a user-friendly conversation response."""
    from .const import (
        ERROR_API,
        ERROR_AUTH,
        ERROR_CONNECT,
        ERROR_RATE_LIMIT,
        ERROR_TIMEOUT,
        ERROR_UNKNOWN,
    )

    if is_invalid_auth_error(err):
        return ERROR_AUTH
    if isinstance(err, openai.RateLimitError):
        return ERROR_RATE_LIMIT
    if isinstance(err, openai.APITimeoutError):
        return ERROR_TIMEOUT
    if isinstance(err, openai.APIConnectionError):
        return ERROR_CONNECT
    if isinstance(err, openai.APIStatusError):
        return ERROR_API
    if isinstance(err, openai.OpenAIError):
        return ERROR_API
    _LOGGER.exception("Unexpected error while talking to xAI")
    return ERROR_UNKNOWN


def extract_response_text(result: Any) -> str:
    """Return the assistant text from a chat completion result."""
    choices = getattr(result, "choices", None) or []
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", None) if message is not None else None
    if content is None:
        return ""
    return str(content).strip()
