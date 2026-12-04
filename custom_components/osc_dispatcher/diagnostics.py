"""Small diagnostics snapshot without action payloads or sender addresses."""

from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime is None:
        return {"listening": False}
    return {
        "listening": runtime.listening,
        "port": runtime.port,
        "trigger_count": len(runtime.definitions),
        "enabled_count": sum(item.get("enabled", True) for item in runtime.definitions),
        "counts": dict(runtime.counts),
    }
