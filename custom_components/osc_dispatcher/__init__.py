"""OSC Dispatcher: incoming OSC messages trigger Home Assistant actions."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

from .const import DOMAIN
from .runtime import DispatcherRuntime

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Start a configured listener."""
    runtime = DispatcherRuntime(hass, entry.entry_id, {**entry.data, **entry.options})
    try:
        await runtime.start()
    except OSError as err:
        await runtime.stop()
        raise ConfigEntryNotReady(f"Cannot listen on UDP port {runtime.port}: {err}") from err
    except Exception as err:
        await runtime.stop()
        raise ConfigEntryError(f"Invalid OSC Dispatcher configuration: {err}") from err
    entry.runtime_data = runtime
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime

    async def shutdown(_event):
        await runtime.stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown))
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    _LOGGER.info("OSC Dispatcher listening on UDP port %s", runtime.port)
    return True


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changed trigger mappings or listener settings."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Release the socket and action tasks."""
    await entry.runtime_data.stop()
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return True
