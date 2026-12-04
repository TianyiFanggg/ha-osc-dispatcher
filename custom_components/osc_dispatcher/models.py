"""Validation and matching, independent of Home Assistant."""

from __future__ import annotations

import ipaddress
import json
import math
from typing import Any

from .const import DEFAULT_COOLDOWN_MS, MATCH_MODES


def validate_address(address: str) -> str:
    """Accept one concrete, case-sensitive OSC address."""
    if (
        not isinstance(address, str)
        or not address.startswith("/")
        or len(address) < 2
        or len(address) > 256
        or address.endswith("/")
        or "//" in address
        or any(ord(c) < 33 or ord(c) > 126 or c in "#*,?[]{}" for c in address)
    ):
        raise ValueError("invalid_address")
    return address


def parse_expected(text: str) -> Any:
    """JSON scalars allow numbers, booleans, null and explicit strings."""
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError) as err:
        raise ValueError("invalid_expected") from err
    if not isinstance(value, (str, int, float, bool, type(None))):
        raise ValueError("invalid_expected")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("invalid_expected")
    return value


def validate_sources(text: str) -> list[str]:
    """Optional IPv4 sender allowlist, one address per line."""
    sources = []
    for line in text.splitlines():
        if value := line.strip():
            try:
                sources.append(str(ipaddress.IPv4Address(value)))
            except ipaddress.AddressValueError as err:
                raise ValueError("invalid_sources") from err
    return list(dict.fromkeys(sources))


def validate_trigger(data: dict[str, Any]) -> dict[str, Any]:
    """Validate saved input before installing a trigger."""
    result = dict(data)
    if not isinstance(result.get("name"), str) or not result["name"].strip():
        raise ValueError("invalid_name")
    result["name"] = result["name"].strip()[:100]
    validate_address(result.get("address", ""))
    if result.get("match", "any") not in MATCH_MODES:
        raise ValueError("invalid_match")
    index = result.get("argument_index", 0)
    cooldown = result.get("cooldown_ms", DEFAULT_COOLDOWN_MS)
    if (
        not isinstance(index, (int, float))
        or not math.isfinite(index)
        or int(index) != index
        or not 0 <= index <= 63
    ):
        raise ValueError("invalid_index")
    if (
        not isinstance(cooldown, (int, float))
        or not math.isfinite(cooldown)
        or not 0 <= cooldown <= 60000
    ):
        raise ValueError("invalid_cooldown")
    result["argument_index"] = int(index)
    result["cooldown_ms"] = int(cooldown)
    if result.get("match") == "equals":
        parse_expected(result.get("expected", ""))
    return result


def matches(trigger: dict[str, Any], address: str, args: list[Any]) -> bool:
    """Match exact addresses and an optional argument predicate."""
    if not trigger.get("enabled", True) or trigger["address"] != address:
        return False
    mode = trigger.get("match", "any")
    if mode == "any":
        return True
    index = int(trigger.get("argument_index", 0))
    if index >= len(args):
        return False
    actual = args[index]
    if mode == "positive":
        return isinstance(actual, (int, float)) and math.isfinite(actual) and actual > 0
    expected = parse_expected(trigger["expected"])
    # OSC boolean true is distinct from numeric 1; int 1 and float 1.0 match.
    if isinstance(actual, bool) != isinstance(expected, bool):
        return False
    return actual == expected


def display_value(value: Any) -> Any:
    """Keep the monitor and event payload JSON serializable and bounded."""
    if isinstance(value, bytes):
        return {"blob_bytes": len(value), "hex": value[:64].hex()}
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [display_value(item) for item in value[:64]]
    if isinstance(value, str):
        return value[:256]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:256]
