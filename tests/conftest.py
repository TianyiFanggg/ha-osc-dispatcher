from __future__ import annotations

from types import MappingProxyType

import pytest
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant


@pytest.fixture
async def hass(tmp_path):
    instance = HomeAssistant(str(tmp_path))
    instance.config_entries = ConfigEntries(instance, {})
    yield instance
    await instance.async_block_till_done()


def make_entry(port=9000, options=None):
    return ConfigEntry(
        version=1,
        minor_version=1,
        domain="osc_dispatcher",
        title="OSC Dispatcher",
        source="user",
        unique_id=None,
        data={"port": port},
        options=options or {},
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )


def trigger(**changes):
    return {
        "id": "test",
        "name": "Evening",
        "address": "/scene/evening",
        "enabled": True,
        "match": "any",
        "argument_index": 0,
        "expected": "1",
        "cooldown_ms": 300,
        "actions": [{"action": "test.record", "data": {"label": "evening"}}],
        **changes,
    }
