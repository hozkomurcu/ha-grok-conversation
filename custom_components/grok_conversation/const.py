"""Constants for the Grok Conversation Agent integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "grok_conversation"

CONF_API_KEY: Final = "api_key"
CONF_LLM_HASS_API: Final = "llm_hass_api"
CONF_MAX_HISTORY_MESSAGES: Final = "max_history_messages"
CONF_MAX_TOKENS: Final = "max_tokens"
CONF_MODEL: Final = "model"
CONF_NAME: Final = "name"
CONF_PROMPT: Final = "prompt"
CONF_TEMPERATURE: Final = "temperature"

LLM_API_NONE: Final = "none"
LLM_API_ASSIST: Final = "assist"

XAI_BASE_URL: Final = "https://api.x.ai/v1"

DEFAULT_NAME: Final = "Grok Conversation Agent"
DEFAULT_MODEL: Final = "grok-4.3"
DEFAULT_TIMEOUT: Final = 30.0
VALIDATION_TIMEOUT: Final = 10.0
DEFAULT_MAX_TOKENS: Final = 1024
DEFAULT_TEMPERATURE: Final = 0.7
DEFAULT_MAX_HISTORY_MESSAGES: Final = 10

MIN_TEMPERATURE: Final = 0.0
MAX_TEMPERATURE: Final = 2.0
TEMPERATURE_STEP: Final = 0.05
MIN_MAX_TOKENS: Final = 1
MAX_MAX_TOKENS: Final = 8192
MIN_MAX_HISTORY_MESSAGES: Final = 0
MAX_MAX_HISTORY_MESSAGES: Final = 50

# Bound memory by retaining only the most recently used conversations.
MAX_CONVERSATIONS: Final = 50
# Bound the Assist tool-calling loop so a model cannot iterate forever.
MAX_TOOL_ITERATIONS: Final = 10

# Kept as an alias so existing imports and tests continue to work.
MAX_HISTORY_MESSAGES: Final = DEFAULT_MAX_HISTORY_MESSAGES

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
ERROR_TOOL_LOOP: Final = (
    "I could not finish controlling the home after several attempts. Please try again."
)
