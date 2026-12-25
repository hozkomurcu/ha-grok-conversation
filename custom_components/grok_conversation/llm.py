"""Home Assistant LLM API helpers for Grok Conversation Agent."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import fields, is_dataclass
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant

from .const import DOMAIN, LLM_API_ASSIST, LLM_API_NONE

_LOGGER = logging.getLogger(__name__)

try:
    from homeassistant.helpers import llm as ha_llm
except ImportError:  # Home Assistant 2024.5.0 does not ship helpers.llm
    ha_llm = None  # type: ignore[assignment]


def llm_helpers_available() -> bool:
    """Return True when this Home Assistant build exposes the LLM helper."""
    return ha_llm is not None and hasattr(ha_llm, "async_get_api")


def is_llm_api_enabled(api_id: str | None) -> bool:
    """Return True when the user selected a real Home Assistant LLM API."""
    return bool(api_id) and api_id != LLM_API_NONE


def async_list_llm_apis(hass: HomeAssistant) -> list[tuple[str, str]]:
    """Return (api_id, label) pairs for the OptionsFlow selector.

    Always includes None. Assist is included when the helper is present, and
    any additional APIs registered on this Home Assistant instance are merged
    in from ``llm.async_get_apis``.
    """
    options: list[tuple[str, str]] = [(LLM_API_NONE, "None")]
    seen = {LLM_API_NONE}

    if not llm_helpers_available():
        return options

    try:
        registered = ha_llm.async_get_apis(hass)
    except Exception:  # pylint: disable=broad-except
        _LOGGER.debug("Unable to list Home Assistant LLM APIs", exc_info=True)
        registered = []

    for api in registered or []:
        api_id = str(getattr(api, "id", "") or "")
        if not api_id or api_id in seen:
            continue
        label = str(getattr(api, "name", None) or api_id)
        options.append((api_id, label))
        seen.add(api_id)

    assist_id = getattr(ha_llm, "LLM_API_ASSIST", LLM_API_ASSIST)
    if assist_id not in seen:
        options.append((assist_id, "Assist"))

    return options


def build_llm_context(user_input: Any) -> Any | None:
    """Build an LLMContext compatible with Home Assistant 2024.6 through 2026.x."""
    if not llm_helpers_available() or not hasattr(ha_llm, "LLMContext"):
        return None

    as_llm_context = getattr(user_input, "as_llm_context", None)
    if callable(as_llm_context):
        try:
            return as_llm_context(DOMAIN)
        except Exception:  # pylint: disable=broad-except
            _LOGGER.debug("ConversationInput.as_llm_context failed", exc_info=True)

    context_cls = ha_llm.LLMContext
    values: dict[str, Any] = {
        "platform": DOMAIN,
        "context": getattr(user_input, "context", None),
        "language": getattr(user_input, "language", None),
        "assistant": "conversation",
        "device_id": getattr(user_input, "device_id", None),
        "user_prompt": getattr(user_input, "text", None),
        "agent_id": getattr(user_input, "agent_id", None),
    }

    field_names = _dataclass_field_names(context_cls)
    if field_names:
        values = {key: value for key, value in values.items() if key in field_names}

    try:
        return context_cls(**values)
    except TypeError:
        # Older LLMContext required user_prompt; newer builds dropped it.
        values.pop("agent_id", None)
        try:
            return context_cls(**values)
        except TypeError:
            values.pop("user_prompt", None)
            try:
                return context_cls(**values)
            except TypeError:
                _LOGGER.debug("Unable to construct LLMContext", exc_info=True)
                return None


async def async_get_llm_api(
    hass: HomeAssistant, api_id: str, user_input: Any
) -> Any | None:
    """Return an LLM API instance, or None when the helper cannot provide one."""
    if not is_llm_api_enabled(api_id) or not llm_helpers_available():
        return None

    llm_context = build_llm_context(user_input)
    if llm_context is None:
        return None

    try:
        return await ha_llm.async_get_api(hass, api_id, llm_context)
    except TypeError:
        # Very old helper signatures accepted (hass, api_id) only.
        try:
            api = ha_llm.async_get_api(hass, api_id)
            if hasattr(api, "async_get_api_instance"):
                return await api.async_get_api_instance(llm_context)
            return api
        except Exception:  # pylint: disable=broad-except
            _LOGGER.warning("Unable to load Home Assistant LLM API %s", api_id)
            return None
    except Exception:  # pylint: disable=broad-except
        _LOGGER.warning("Unable to load Home Assistant LLM API %s", api_id, exc_info=True)
        return None


def format_tools_for_openai(llm_api: Any) -> list[dict[str, Any]]:
    """Convert Home Assistant LLM tools into OpenAI Chat Completions tools."""
    tools = getattr(llm_api, "tools", None) or []
    custom_serializer = getattr(llm_api, "custom_serializer", None)
    formatted: list[dict[str, Any]] = []
    for tool in tools:
        name = getattr(tool, "name", None)
        if not name:
            continue
        function: dict[str, Any] = {
            "name": str(name),
            "parameters": convert_schema_to_json(
                getattr(tool, "parameters", None), custom_serializer
            ),
        }
        description = getattr(tool, "description", None)
        if description:
            function["description"] = str(description)
        formatted.append({"type": "function", "function": function})
    return formatted


def convert_schema_to_json(
    schema: Any, custom_serializer: Callable[[Any], Any] | None = None
) -> dict[str, Any]:
    """Convert a voluptuous/probatio tool schema into JSON Schema."""
    converted = _convert_schema(schema, custom_serializer)
    if not isinstance(converted, dict):
        return {"type": "object", "properties": {}}
    if converted.get("type") != "object":
        return {"type": "object", "properties": {"value": converted}, "required": ["value"]}
    converted.setdefault("properties", {})
    return converted


def build_tool_input(tool_name: str, tool_args: dict[str, Any], call_id: str) -> Any:
    """Create a ToolInput that works across Home Assistant LLM helper versions."""
    if not llm_helpers_available() or not hasattr(ha_llm, "ToolInput"):
        return {"tool_name": tool_name, "tool_args": tool_args, "id": call_id}

    tool_input_cls = ha_llm.ToolInput
    kwargs: dict[str, Any] = {"tool_name": tool_name, "tool_args": tool_args}
    field_names = _dataclass_field_names(tool_input_cls)
    if not field_names or "id" in field_names:
        kwargs["id"] = call_id
    try:
        return tool_input_cls(**kwargs)
    except TypeError:
        kwargs.pop("id", None)
        return tool_input_cls(**kwargs)


async def async_call_llm_tool(llm_api: Any, tool_input: Any) -> dict[str, Any]:
    """Execute a tool through the LLM API and return a JSON-serializable result."""
    try:
        result = await llm_api.async_call_tool(tool_input)
    except Exception as err:  # pylint: disable=broad-except
        payload: dict[str, Any] = {"error": type(err).__name__}
        if str(err):
            payload["error_text"] = str(err)
        return payload
    return serialize_tool_result(result)


def serialize_tool_result(result: Any) -> dict[str, Any]:
    """Normalize ToolResult objects and plain dictionaries for the model."""
    if result is None:
        return {}

    if hasattr(result, "data") and not isinstance(result, Mapping):
        data = result.data
        payload = _as_json_object(data)
        if getattr(result, "error", False):
            payload = {"error": True, **payload}
        return payload

    return _as_json_object(result)


def dump_tool_result(result: dict[str, Any]) -> str:
    """Serialize a tool result for a Chat Completions tool message."""
    return json.dumps(result, default=str)


def parse_tool_arguments(raw_arguments: Any) -> dict[str, Any]:
    """Parse tool-call arguments from the model into a dictionary."""
    if raw_arguments is None or raw_arguments == "":
        return {}
    if isinstance(raw_arguments, dict):
        return raw_arguments
    if isinstance(raw_arguments, str):
        parsed = json.loads(raw_arguments)
        if isinstance(parsed, dict):
            return parsed
        return {"value": parsed}
    raise ValueError("Tool arguments must be a JSON object")


def _as_json_object(value: Any) -> dict[str, Any]:
    """Coerce a tool payload into a JSON object."""
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return {"result": _json_safe(value)}


def _json_safe(value: Any) -> Any:
    """Convert nested values into JSON-serializable data."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _dataclass_field_names(cls: Any) -> set[str]:
    """Return dataclass field names when available."""
    if is_dataclass(cls):
        return {item.name for item in fields(cls)}
    annotations = getattr(cls, "__annotations__", None)
    if isinstance(annotations, dict):
        return set(annotations)
    return set()


def _convert_schema(
    schema: Any, custom_serializer: Callable[[Any], Any] | None
) -> Any:
    """Recursively convert a schema node into JSON Schema."""
    if custom_serializer is not None:
        try:
            custom = custom_serializer(schema)
        except Exception:  # pylint: disable=broad-except
            custom = None
        else:
            unsupported = _unsupported_sentinel()
            if custom is not None and custom is not unsupported and custom != schema:
                return custom

    if schema is None:
        return {"type": "object", "properties": {}}

    if schema is str or schema is vol.Schema(str).schema:
        return {"type": "string"}
    if schema is int:
        return {"type": "integer"}
    if schema is float:
        return {"type": "number"}
    if schema is bool:
        return {"type": "boolean"}

    if isinstance(schema, vol.Schema):
        return _convert_schema(schema.schema, custom_serializer)

    if isinstance(schema, Mapping):
        return _convert_mapping_schema(schema, custom_serializer)

    if isinstance(schema, list):
        if len(schema) == 1:
            return {"type": "array", "items": _convert_schema(schema[0], custom_serializer)}
        return {
            "type": "array",
            "items": {
                "anyOf": [_convert_schema(item, custom_serializer) for item in schema]
            },
        }

    if isinstance(schema, tuple):
        return {
            "type": "array",
            "prefixItems": [
                _convert_schema(item, custom_serializer) for item in schema
            ],
        }

    class_name = type(schema).__name__
    if class_name == "All":
        return _convert_all(schema, custom_serializer)
    if class_name in {"Any", "Union"}:
        validators = getattr(schema, "validators", ())
        return {
            "anyOf": [_convert_schema(item, custom_serializer) for item in validators]
        }
    if class_name == "Coerce":
        return _convert_schema(getattr(schema, "type", str), custom_serializer)
    if class_name == "In":
        container = list(getattr(schema, "container", []) or [])
        result: dict[str, Any] = {"enum": [_json_safe(item) for item in container]}
        types = {type(item) for item in container}
        if types == {str}:
            result["type"] = "string"
        elif types <= {int}:
            result["type"] = "integer"
        elif types <= {int, float}:
            result["type"] = "number"
        return result
    if class_name == "Range":
        result = {"type": "number"}
        minimum = getattr(schema, "min", None)
        maximum = getattr(schema, "max", None)
        if minimum is not None:
            result["minimum"] = minimum
        if maximum is not None:
            result["maximum"] = maximum
        return result
    if class_name == "Length":
        result = {"type": "string"}
        minimum = getattr(schema, "min", None)
        maximum = getattr(schema, "max", None)
        if minimum is not None:
            result["minLength"] = minimum
        if maximum is not None:
            result["maxLength"] = maximum
        return result
    if class_name == "Clamp":
        return _convert_schema(vol.Range(
            min=getattr(schema, "min", None),
            max=getattr(schema, "max", None),
        ), custom_serializer)
    if class_name == "Match":
        pattern = getattr(getattr(schema, "pattern", None), "pattern", None)
        result = {"type": "string"}
        if pattern:
            result["pattern"] = pattern
        return result
    if class_name in {"Maybe", "Optional"}:
        inner = getattr(schema, "validator", None) or getattr(schema, "schema", schema)
        return _convert_schema(inner, custom_serializer)

    if schema is vol.ALLOW_EXTRA or schema is vol.PREVENT_EXTRA:
        return {}

    if callable(schema) and not isinstance(schema, type):
        return {}

    if isinstance(schema, type):
        return _convert_schema(schema, None)

    return {}


def _convert_mapping_schema(
    schema: Mapping[Any, Any], custom_serializer: Callable[[Any], Any] | None
) -> dict[str, Any]:
    """Convert a voluptuous mapping schema into a JSON object schema."""
    properties: dict[str, Any] = {}
    required: list[str] = []

    for key, value in schema.items():
        if key is vol.ALLOW_EXTRA or key is vol.PREVENT_EXTRA:
            continue
        name, is_required = _schema_key_info(key)
        if name is None:
            continue
        properties[name] = _convert_schema(value, custom_serializer)
        description = getattr(key, "description", None)
        if description and isinstance(properties[name], dict):
            properties[name].setdefault("description", str(description))
        default = getattr(key, "default", None)
        if default is not None and default is not vol.UNDEFINED:
            try:
                default_value = default() if callable(default) else default
            except Exception:  # pylint: disable=broad-except
                default_value = None
            if default_value is not None and isinstance(properties[name], dict):
                properties[name].setdefault("default", _json_safe(default_value))
        if is_required:
            required.append(name)

    result: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        result["required"] = required
    return result


def _convert_all(
    schema: Any, custom_serializer: Callable[[Any], Any] | None
) -> dict[str, Any]:
    """Merge an All validator into a single JSON Schema object."""
    merged: dict[str, Any] = {}
    for validator in getattr(schema, "validators", ()):
        converted = _convert_schema(validator, custom_serializer)
        if not isinstance(converted, dict):
            continue
        if merged.get("type") == "integer" and converted.get("type") == "number":
            converted = {**converted, "type": "integer"}
        merged.update(converted)
    return merged or {"type": "string"}


def _schema_key_info(key: Any) -> tuple[str | None, bool]:
    """Return the property name and whether a mapping key is required."""
    if isinstance(key, str):
        return key, False

    name = getattr(key, "schema", None)
    if not isinstance(name, str):
        return None, False

    class_name = type(key).__name__
    if class_name == "Required" or getattr(key, "required", False) is True:
        return name, True
    return name, False


def _unsupported_sentinel() -> Any:
    """Return voluptuous_openapi/probatio UNSUPPORTED when present."""
    for module_name in ("voluptuous_openapi", "probatio"):
        try:
            module = __import__(module_name)
        except ImportError:
            continue
        sentinel = getattr(module, "UNSUPPORTED", None)
        if sentinel is not None:
            return sentinel
    return object()


def merge_model_ids(
    preferred: Iterable[str], discovered: Iterable[str], current: str | None = None
) -> list[str]:
    """Merge static and discovered model IDs while preserving a stable order."""
    merged: list[str] = []
    seen: set[str] = set()
    for model in [*preferred, *discovered, *([current] if current else [])]:
        model_id = str(model).strip()
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        merged.append(model_id)
    return merged


def extract_model_ids(result: Any) -> list[str]:
    """Extract model IDs from an OpenAI-compatible models.list() response."""
    data = getattr(result, "data", result)
    if data is None:
        return []

    ids: list[str] = []
    try:
        iterator = iter(data)
    except TypeError:
        return []

    for item in iterator:
        model_id = getattr(item, "id", None)
        if model_id is None and isinstance(item, Mapping):
            model_id = item.get("id")
        if model_id:
            ids.append(str(model_id))
    return ids
