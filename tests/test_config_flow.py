import json
import socket
from pathlib import Path

from conftest import make_entry, trigger
from homeassistant import loader

from custom_components.osc_dispatcher import async_setup_entry, async_unload_entry
from custom_components.osc_dispatcher.config_flow import (
    DispatcherOptionsFlow,
    OSCDispatcherConfigFlow,
    validate_listener,
)
from custom_components.osc_dispatcher.const import DOMAIN
from custom_components.osc_dispatcher.runtime import DispatcherRuntime


def flow_for(hass, options=None):
    entry = make_entry(options=options)
    hass.config_entries._entries[entry.entry_id] = entry
    flow = DispatcherOptionsFlow()
    flow.hass = hass
    flow.handler = entry.entry_id
    return flow, entry


async def test_new_listener_checks_occupied_port(hass):
    flow = OSCDispatcherConfigFlow()
    flow.hass = hass
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", 0))
        port = sock.getsockname()[1]
        result = await flow.async_step_user({"port": port})
        assert result["errors"] == {"port": "cannot_bind"}
    result = await flow.async_step_user({"port": port})
    assert result["type"] == "create_entry"
    assert result["data"]["port"] == port


async def test_native_action_editor_and_add_preserve_listener_settings(hass):
    flow, _ = flow_for(hass, {"port": 9234, "allowed_sources": "127.0.0.1"})
    await flow.async_step_add()
    result = await flow.async_step_trigger(trigger())
    assert result["step_id"] == "actions"
    assert next(iter(result["data_schema"].schema.values())).selector_type == "action"
    raw = [{"action": "scene.turn_on", "target": {"entity_id": "scene.evening"}}]
    result = await flow.async_step_actions({"actions": raw})
    assert result["type"] == "create_entry"
    assert result["data"]["port"] == 9234
    assert result["data"]["triggers"][0]["actions"] == raw
    json.dumps(result["data"])  # Templates/validators must not enter persisted config.


async def test_invalid_rule_and_empty_actions_show_errors(hass):
    flow, _ = flow_for(hass)
    await flow.async_step_add()
    result = await flow.async_step_trigger(trigger(address="/a/*"))
    assert result["errors"]["base"] == "invalid_address"
    await flow.async_step_trigger(trigger())
    result = await flow.async_step_actions({"actions": []})
    assert result["errors"]["base"] == "empty_actions"
    result = await flow.async_step_actions({"actions": [{"action": "not a service"}]})
    assert result["errors"]["base"] == "invalid_actions"


async def test_edit_preserves_id_and_other_triggers(hass):
    flow, _ = flow_for(hass, {"triggers": [trigger(), trigger(id="second")]})
    await flow.async_step_edit({"trigger_id": "test"})
    await flow.async_step_trigger(trigger(name="Updated", enabled=False))
    result = await flow.async_step_actions(
        {"actions": [{"action": "scene.turn_on", "target": {"entity_id": "scene.night"}}]}
    )
    items = result["data"]["triggers"]
    assert [item["id"] for item in items] == ["test", "second"]
    assert items[0]["name"] == "Updated"
    assert not items[0]["enabled"]
    assert items[1] == trigger(id="second")


async def test_delete_only_removes_selected_mapping(hass):
    flow, _ = flow_for(hass, {"triggers": [trigger(), trigger(id="second")]})
    result = await flow.async_step_delete({"trigger_id": "test"})
    assert result["step_id"] == "delete_confirm"
    result = await flow.async_step_delete_confirm({"confirm": True})
    assert [item["id"] for item in result["data"]["triggers"]] == ["second"]


async def test_stale_flow_does_not_overwrite_newer_triggers(hass):
    flow, entry = flow_for(hass, {"triggers": [trigger()]})
    await flow.async_step_edit({"trigger_id": "test"})
    hass.config_entries.async_update_entry(entry, options={"triggers": [trigger(name="Elsewhere")]})
    result = await flow.async_step_actions({"actions": trigger()["actions"]})
    assert result["type"] == "abort"
    assert result["reason"] == "config_changed"


async def test_listener_update_preserves_all_triggers_and_detects_duplicates(hass):
    flow, entry = flow_for(hass, {"triggers": [trigger()]})
    other = make_entry(9001)
    hass.config_entries._entries[other.entry_id] = other
    assert await validate_listener(hass, {"port": 9001}, entry) == {"port": "port_in_use"}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", 0))
        port = sock.getsockname()[1]
    result = await flow.async_step_listener({"port": port, "allowed_sources": ""})
    assert result["data"]["triggers"] == [trigger()]


async def test_monitor_learns_selected_snapshot_not_newest_packet(hass):
    flow, entry = flow_for(hass)
    runtime = DispatcherRuntime(hass, entry.entry_id, {"port": 0, "triggers": []})
    await runtime.start()
    hass.data[DOMAIN] = {entry.entry_id: runtime}
    try:
        runtime.receive("/artnet/on", [1], ("127.0.0.1", 1))
        await flow.async_step_monitor()
        runtime.receive("/scene/newer", [0], ("127.0.0.1", 1))
        result = await flow.async_step_monitor({"message": "0"})
        assert result["step_id"] == "trigger"
        assert flow._draft["address"] == "/artnet/on"
    finally:
        await runtime.stop()


async def test_integration_setup_unload_releases_udp(hass):
    entry = make_entry(0)
    hass.config_entries._entries[entry.entry_id] = entry
    assert await async_setup_entry(hass, entry)
    port = entry.runtime_data.port
    assert hass.data[DOMAIN][entry.entry_id].listening
    assert await async_unload_entry(hass, entry)
    assert entry.entry_id not in hass.data[DOMAIN]
    await entry._async_process_on_unload(hass)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", port))


def test_packaged_manifest_and_translations():
    root = Path(__file__).parents[1] / "custom_components/osc_dispatcher"
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["domain"] == root.name
    assert manifest["config_flow"]
    strings = json.loads((root / "strings.json").read_text())
    assert strings == json.loads((root / "translations/en.json").read_text())
    for step in ["add", "edit", "delete", "monitor", "listener"]:
        assert step in strings["options"]["step"]["init"]["menu_options"]


async def test_discovered_integration_starts_real_config_flow(hass):
    loader.async_setup(hass)
    integration = await loader.async_get_integration(hass, DOMAIN)
    assert integration.version == "0.1.0"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    assert result["step_id"] == "user"
    hass.config_entries.flow.async_abort(result["flow_id"])
