"""Tests for xAI API helpers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import openai
import pytest

from custom_components.grok_conversation.api import (
    async_create_client,
    async_validate_api_key,
    create_async_client,
    error_message_for_exception,
    extract_response_text,
    is_invalid_auth_error,
)
from custom_components.grok_conversation.const import (
    ERROR_API,
    ERROR_AUTH,
    ERROR_CONNECT,
    ERROR_RATE_LIMIT,
    ERROR_TIMEOUT,
    XAI_BASE_URL,
)


def _status_error(cls: type[Exception], message: str, status_code: int) -> Exception:
    err = cls.__new__(cls)
    Exception.__init__(err, message)
    err.status_code = status_code  # type: ignore[attr-defined]
    err.message = message  # type: ignore[attr-defined]
    return err


def test_create_async_client_uses_xai_base_url() -> None:
    with patch("custom_components.grok_conversation.api.AsyncOpenAI") as mock_cls:
        instance = MagicMock()
        instance.platform_headers = {"x": "y"}
        mock_cls.return_value = instance
        client = create_async_client("test-key")
        mock_cls.assert_called_once_with(api_key="test-key", base_url=XAI_BASE_URL)
        assert client is instance


@pytest.mark.asyncio
async def test_async_create_client_uses_executor(hass) -> None:
    with patch(
        "custom_components.grok_conversation.api.create_async_client",
        return_value="client",
    ) as mock_create:
        result = await async_create_client(hass, "abc")
        hass.async_add_executor_job.assert_awaited()
        mock_create.assert_called_once_with("abc")
        assert result == "client"


def test_invalid_auth_detects_authentication_and_permission_errors() -> None:
    auth = _status_error(openai.AuthenticationError, "unauthorized", 401)
    denied = _status_error(openai.PermissionDeniedError, "forbidden", 403)
    assert is_invalid_auth_error(auth)
    assert is_invalid_auth_error(denied)


def test_invalid_auth_detects_xai_http_400_bad_key() -> None:
    err = _status_error(
        openai.BadRequestError, "Incorrect API key provided", 400
    )
    assert is_invalid_auth_error(err)


def test_bad_request_without_key_message_is_not_auth() -> None:
    err = _status_error(openai.BadRequestError, "model not found", 400)
    assert not is_invalid_auth_error(err)


def test_error_messages_are_user_friendly() -> None:
    assert error_message_for_exception(
        _status_error(openai.AuthenticationError, "nope", 401)
    ) == ERROR_AUTH
    assert error_message_for_exception(
        _status_error(openai.BadRequestError, "Incorrect API key provided", 400)
    ) == ERROR_AUTH
    assert error_message_for_exception(
        _status_error(openai.RateLimitError, "slow down", 429)
    ) == ERROR_RATE_LIMIT
    timeout = openai.APITimeoutError.__new__(openai.APITimeoutError)
    Exception.__init__(timeout, "timed out")
    assert error_message_for_exception(timeout) == ERROR_TIMEOUT
    connect = openai.APIConnectionError.__new__(openai.APIConnectionError)
    Exception.__init__(connect, "offline")
    assert error_message_for_exception(connect) == ERROR_CONNECT
    assert error_message_for_exception(
        _status_error(openai.InternalServerError, "boom", 500)
    ) == ERROR_API


def test_extract_response_text() -> None:
    result = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="  Hello  "))]
    )
    assert extract_response_text(result) == "Hello"
    assert extract_response_text(SimpleNamespace(choices=[])) == ""


@pytest.mark.asyncio
async def test_validate_api_key_lists_models(hass) -> None:
    client = MagicMock()
    client.models.list = AsyncMock(return_value=[])
    with patch(
        "custom_components.grok_conversation.api.async_create_client",
        AsyncMock(return_value=client),
    ):
        await async_validate_api_key(hass, "good-key")
        client.models.list.assert_awaited()
