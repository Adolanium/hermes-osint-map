"""Declare this plugin's tools with the Hermes Python SDK.

The SDK builds a tool's schema from Python types. These tools have hand-written JSON schemas, so
``declare`` publishes them unchanged. The SDK also leaves some slips in the arguments alone that
Hermes repairs for ``register(ctx)`` tools. ``repair`` makes the same repairs, so a call that
worked before still works.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any

from hermes_sdk import Plugin, ToolCall, ToolParams

_CONTAINERS = {"object": dict, "array": list}


def _is_unset(value: object, kind: str) -> bool:
    """True for how a model that fills every optional field spells "not set"."""
    if isinstance(value, str):
        return not value.strip() and kind in ("integer", "number", "boolean")
    return value is None or (value == {} and kind != "object")


def _number(text: str, kind: str) -> object:
    try:
        return int(text)
    except ValueError:
        pass
    try:
        value = float(text)
    except ValueError:
        return text
    if math.isfinite(value) and value.is_integer():
        return int(value)
    return value if math.isfinite(value) and kind == "number" else text


def _from_text(text: str, kind: str) -> object:
    if kind in ("integer", "number"):
        return _number(text, kind)
    if kind == "boolean":
        return {"true": True, "false": False}.get(text.strip().lower(), text)
    if kind in _CONTAINERS:
        try:
            value = json.loads(text)
        except ValueError:
            return text
        return value if isinstance(value, _CONTAINERS[kind]) else text
    return text


def _repair_value(value: Any, schema: Any) -> Any:
    kind = schema.get("type") if isinstance(schema, Mapping) else None
    if not isinstance(kind, str):
        return value
    if isinstance(value, str):
        value = _from_text(value, kind)
    if kind == "object" and isinstance(value, dict):
        fields = schema.get("properties", {})
        return {key: _repair_value(item, fields.get(key)) for key, item in value.items()}
    if kind == "array" and isinstance(value, list):
        return [_repair_value(item, schema.get("items")) for item in value]
    return value


def repair(arguments: Mapping[str, Any], parameters: Mapping[str, Any]) -> dict[str, Any]:
    properties, required = parameters["properties"], parameters.get("required", ())
    repaired = {}
    for key, value in arguments.items():
        schema = properties.get(key, {})
        kind = schema.get("type")
        if isinstance(kind, str) and key not in required and _is_unset(value, kind):
            continue
        if kind == "array" and value is not None and not isinstance(value, (list, str)):
            value = [value]
        repaired[key] = _repair_value(value, schema)
    return repaired


def declare(plugin: Plugin, schema: Mapping[str, Any], handler: Callable[..., str], *,
            toolset: str, emoji: str = "") -> None:
    """Publish ``schema`` as it is and call ``handler(arguments, session_id=...)``."""
    parameters = schema["parameters"]

    class Arguments(ToolParams, strict=False, extra="allow"):
        @classmethod
        def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return deepcopy(parameters)

    def run(call: ToolCall, arguments: Arguments) -> str:
        return handler(repair(arguments.model_extra or {}, parameters), session_id=call.session_id)

    run.__name__ = schema["name"]
    run.__doc__ = schema["description"]
    plugin.tool(run, toolset=toolset, emoji=emoji)
