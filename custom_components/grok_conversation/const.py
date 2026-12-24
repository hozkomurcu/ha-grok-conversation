"""Constants for the Grok Conversation Agent integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "grok_conversation"

CONF_API_KEY: Final = "api_key"
CONF_MODEL: Final = "model"
CONF_PROMPT: Final = "prompt"

XAI_BASE_URL: Final = "https://api.x.ai/v1"

DEFAULT_MODEL: Final = "grok-4.3"
DEFAULT_TIMEOUT: Final = 30.0
VALIDATION_TIMEOUT: Final = 10.0
DEFAULT_MAX_TOKENS: Final = 1024
DEFAULT_TEMPERATURE: Final = 0.7

# Keep the last 10 user/assistant messages for each conversation_id.
MAX_HISTORY_MESSAGES: Final = 10
# Bound memory by retaining only the most recently used conversations.
MAX_CONVERSATIONS: Final = 50

# Current xAI text models as of December 2026. Users can still type any model ID.
SUPPORTED_MODELS: Final[tuple[str, ...]] = (
    "grok-4.3",
    "grok-4.20",
    "grok-4.20-non-reasoning",
    "grok-4.5",
    "grok-4.6",
    "grok-4.7",
)

DEFAULT_PROMPT: Final = (
    "You are Grok, a witty and slightly sarcastic smart home assistant running "
    "inside Home Assistant. Be concise, clear, and helpful. Prefer short answers "
    "that sound natural when spoken aloud. If you cannot control a device or do "
    "not know a home state, say so plainly instead of inventing actions or facts."
)

ERROR_AUTH: Final = (
    "The xAI API key was rejected. Check the key in the Grok Conversation Agent "
    "settings and try again."
)
ERROR_RATE_LIMIT: Final = (
    "xAI is rate limiting requests right now. Please wait a moment and try again."
)
ERROR_TIMEOUT: Final = (
    "The request to xAI timed out. Please try again in a moment."
)
ERROR_CONNECT: Final = (
    "I could not reach the xAI API. Check the network connection and try again."
)
ERROR_API: Final = (
    "xAI returned an error while generating a response. Please try again."
)
ERROR_EMPTY: Final = "xAI returned an empty response. Please try again."
ERROR_UNKNOWN: Final = (
    "Something went wrong while talking to Grok. Please try again."
)
