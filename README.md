# Grok Conversation Agent

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Grok Conversation Agent** is an open-source Home Assistant custom integration that adds xAI Grok as an Assist conversation agent. It talks to the OpenAI-compatible xAI API and is installable through HACS as a custom repository.

- Repository: [hozkomurcu/ha-grok-conversation](https://github.com/hozkomurcu/ha-grok-conversation)
- Domain: `grok_conversation`
- Minimum Home Assistant version: 2024.5.0

## Features

- UI setup with an xAI API key and a lightweight connection check
- Clear setup errors for invalid authentication, connection failures, and unexpected problems
- Options flow for model selection and a multiline system prompt
- Current xAI models in the selector (`grok-4.3`, `grok-4.20`, `grok-4.20-non-reasoning`, `grok-4.5`, `grok-4.6`, `grok-4.7`), plus free-text entry for any new model ID
- Default personality that is witty, slightly sarcastic, concise, and clear
- Multi-turn memory keyed by `conversation_id`, keeping the last 10 messages
- Bounded in-memory history across conversations
- User-friendly spoken responses for authentication errors, rate limits, timeouts, connection failures, and other API errors
- Compatible with Home Assistant 2024.5 through 2026.x

## Installation

### HACS custom repository

1. Open HACS in Home Assistant.
2. Open the three-dot menu and choose **Custom repositories**.
3. Add `https://github.com/hozkomurcu/ha-grok-conversation` with category **Integration**.
4. Search for **Grok Conversation Agent** and download it.
5. Restart Home Assistant.

### Manual installation

1. Copy `custom_components/grok_conversation` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Configuration

1. In Home Assistant, go to **Settings → Devices & services → Add integration**.
2. Search for **Grok Conversation Agent**.
3. Paste an API key from [console.x.ai](https://console.x.ai).
4. After setup, open the integration **Configure** screen to change the model or system prompt.
5. In **Settings → Voice assistants**, edit an Assist pipeline and set **Conversation agent** to **Grok Conversation Agent**.

The default model is `grok-4.3`. If xAI publishes a newer model ID, type it into the model field.

## API

The integration uses the official `openai` Python library with:

- Base URL: `https://api.x.ai/v1`
- Chat Completions for Assist replies
- `GET /v1/models` to validate the API key during setup

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).

Copyright 2026 Haydar Özkömürcü.
