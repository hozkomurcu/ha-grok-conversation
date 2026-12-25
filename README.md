# Grok Conversation Agent

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Grok Conversation Agent** is an open-source Home Assistant custom integration that adds xAI Grok as an Assist conversation agent. It talks to the OpenAI-compatible xAI API and is installable through HACS as a custom repository.

- Repository: [hozkomurcu/ha-grok-conversation](https://github.com/hozkomurcu/ha-grok-conversation)
- Domain: `grok_conversation`
- Minimum Home Assistant version: 2024.5.0
- Current version: 1.1.0

## Features

- UI setup with an optional agent name and an xAI API key, plus a lightweight connection check
- Multiple Grok agents, each with its own name, model, language pipeline, and system prompt
- Reauthentication and reconfigure flows so a rejected or rotated API key can be replaced without deleting the integration
- Options flow for model selection, a multiline system prompt, temperature, maximum tokens, and conversation history length
- Dynamic model list fetched from the xAI API, merged with the built-in model IDs, with free-text entry for any new model ID
- Optional Home Assistant Assist / LLM API device control: Grok can call Assist tools, receive the results, and speak a final answer
- Plain chat when the LLM API is set to None, including on Home Assistant versions where a specific LLM helper differs
- Current xAI models in the selector (`grok-4.3`, `grok-4.20`, `grok-4.20-non-reasoning`, `grok-4.5`, `grok-4.6`, `grok-4.7`)
- Default personality that is witty, slightly sarcastic, concise, and clear
- Multi-turn memory keyed by `conversation_id`; the default keeps the last 10 messages, and `0` disables history
- Bounded in-memory history across conversations
- User-friendly spoken responses for authentication errors, rate limits, timeouts, connection failures, and other API errors
- English and Turkish UI translations
- Compatible with Home Assistant 2024.5 through 2026.x and existing v1.0.0 config entries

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
3. Optionally enter an agent name, then paste an API key from [console.x.ai](https://console.x.ai).
4. Repeat the setup flow to add another Grok agent with a different name, model, or prompt.
5. After setup, open the integration **Configure** screen to change the model, system prompt, Assist control, temperature, maximum tokens, or history length.
6. If the API key is rejected, use the reauthentication prompt. To replace a working key, open the integration menu and choose **Reconfigure**.
7. In **Settings → Voice assistants**, edit an Assist pipeline and set **Conversation agent** to the Grok agent you want to use.

The default model is `grok-4.3`. If xAI publishes a newer model ID, type it into the model field.

### Assist device control

By default the LLM API option is **None**, which keeps plain chat. Set it to **Assist** (or another available Home Assistant LLM API) to let Grok control devices that are exposed to Assist. Home Assistant supplies the tool list and prompt context; Grok calls those tools through the xAI Chat Completions API and then returns a spoken response.

Existing v1.0.0 entries keep working without changes. They continue as plain chat until Assist is enabled in options.

## API

The integration uses the official `openai` Python library with:

- Base URL: `https://api.x.ai/v1`
- Chat Completions for Assist replies, including tool calling when an LLM API is enabled
- `GET /v1/models` to validate the API key and to refresh the model selector

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).

Copyright 2026 Haydar Özkömürcü.
