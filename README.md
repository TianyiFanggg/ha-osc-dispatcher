<img alt="OSC Dispatcher: blue toggle switch whose orange knob carries the OSC slash" src="custom_components/osc_dispatcher/brand/icon@2x.png" width="160" height="160">

# OSC Dispatcher

**Incoming OSC message → Home Assistant actions.**

An independent Home Assistant custom integration for triggering scenes, switches,
scripts and other native HA actions from TouchOSC, TouchDesigner, QLab or another
OSC sender. Version **0.1.1** (adds the integration icon; no functional changes).

This is an independent community integration, not an official Home Assistant,
Open Home Foundation or HACS product. Names of compatible projects identify
compatibility and do not imply endorsement.

| OSC address | Example action |
| --- | --- |
| `/artnet/on` | Turn on HA DMX Link's **Art-Net Enable** switch |
| `/artnet/off` | Turn off **Art-Net Enable** |
| `/scene/evening` | Activate your evening scene |
| `/show/start` | Run several Home Assistant actions in sequence |

## Install

### HACS / Marketplace (recommended)

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TianyiFanggg&repository=ha-osc-dispatcher&category=integration)

1. Use the button above, or open **HACS → Custom repositories**.
2. Add `https://github.com/TianyiFanggg/ha-osc-dispatcher` with type **Integration**.
3. Find **OSC Dispatcher** and choose **Download**.
4. Restart Home Assistant.
5. Open **Settings → Devices & services → Add integration → OSC Dispatcher**.
6. Configure the listen port, then open **Configure → Add trigger**.

This is available as a custom repository. It is not yet listed in the default
HACS catalog. On newer HA versions the same link opens Marketplace.

### Manual

1. Extract this archive.
2. Copy `custom_components/osc_dispatcher` to
   `/config/custom_components/osc_dispatcher` on Home Assistant.
3. Restart Home Assistant.
4. Open **Settings → Devices & services → Add integration → OSC Dispatcher**.
5. Set the UDP listen port, default **9000**.
6. Open **Configure → Add trigger** to create a mapping.

The archive contains the entire source project; copy the integration folder,
not the outer project folder. No separate add-on or Node-RED instance is needed.
Home Assistant installs the declared `python-osc` dependency during setup.

[中文安装与配置](docs/OSC_Dispatcher_Quickstart_zh.md)

## Create a trigger

Each trigger has a name, exact OSC address, match mode, argument index, cooldown,
enabled checkbox and an action sequence. The action sequence uses **Home
Assistant's native action editor**, including its entity and target selectors.

| Match mode | Behavior |
| --- | --- |
| Every message | Trigger on any message at the exact address, including no arguments |
| Argument > 0 | Trigger on a positive number or boolean true; ignore button release `0` |
| Argument equals | Match the selected argument against an explicit JSON scalar |

Argument indexes start at **0**. In **Argument equals**, enter `1`, `0.5`, `true`,
`false`, `null`, or a quoted string such as `"go"`. Numeric `1` and `1.0` compare
equal; boolean `true` and string `"1"` are distinct from numeric `1`.

The default cooldown is **300 ms**. A trigger also ignores repeated messages
while its action sequence is still running; it does not accumulate queued runs.
Different triggers can run independently. Actions within one trigger run in
the order shown in the native action editor, unless you explicitly use a
parallel action. Multiple triggers may share the same address.

The action templates can access:

- `trigger.address`
- `trigger.args` (for example `trigger.args[0]`)
- `trigger.source_ip` and `trigger.source_port`
- `trigger.id`, `trigger.name`, `trigger.entry_id`

A matched trigger also fires `osc_dispatcher_triggered` on HA's event bus.
Raw incoming packets do not generate HA events or recorder state updates.

## Learn an address and inspect results

1. Send an OSC message to the Home Assistant IPv4 address and configured port.
2. Open **Configure → Recent messages / Learn address**.
3. Select **Refresh messages** and submit to refresh the snapshot.
4. Select a received message and submit to create a trigger with its address.

This is a manually refreshed snapshot, not a streaming dashboard. It shows
received, triggered, failed and suppressed counts plus recent execution status.
The last 30 messages and executions are kept in memory, and reset on listener
reload or HA restart. The form displays the 10 newest received messages.

## HA DMX Link

HA DMX Link already exposes the native switch **Art-Net Enable**. Bind
`/artnet/on` to **Switch: Turn on** and select that entity in HA. The entity ID
depends on your installation; the integration does not guess it.

If a scene should take over from Art-Net, configure `/scene/evening` with two
actions: turn off **Art-Net Enable**, then activate your chosen scene. This
sequence is your explicit configuration, not an automatic side effect.

The separate **Blackout** switch remains independently controlled. OSC
Dispatcher does not alter HA DMX Link's patch mappings.

## Listener behavior and scope

- IPv4 UDP, with multiple instances on different ports.
- Exact case-sensitive addresses only; no wildcard address matching in v0.1.
- OSC bundles are accepted. Their messages are processed on arrival;
  future timetags are deliberately ignored. This is not a show timecode scheduler.
- Maximum 8192 bytes and 64 messages per UDP packet, 128 triggers per listener.
- Only saved, enabled mappings can execute actions. Unknown addresses have no action.
- Optional allowed sender IPv4 addresses, one per line. OSC UDP has no
  authentication; use this on your local control network.
- Saving options restarts the listener and cancels any currently running
  action sequences. Mappings persist in HA's config entry options.
- Disabling/removing the integration closes its UDP socket and stops its actions.

This version focuses on discrete triggers. Outgoing OSC, automatic HA state
feedback, continuous fader mapping, chord/sequence matching and a custom sidebar
are outside this release.

## Validation

Tested locally against **Home Assistant Core 2026.2.3**, Python 3.13 and
`python-osc 1.10.2`. Tests exercise real UDP sockets and HA's actual Script
runner, plus config flow creation/edit/delete and lifecycle cleanup. UI labels
and native selector schemas are packaged and validated; the UI and physical
devices have not been tested on the user's HA instance. Other HA versions
require verification.

```sh
uv venv --python 3.13
uv pip install '.[test]'
uv run pytest -q
uv run ruff check .
```

The only warning during testing comes from HA's existing aiohttp application
class deprecation, not from an OSC Dispatcher test failure.

## Project references and publishing

[Research and design notes](docs/RESEARCH.md) summarize the OSC projects reviewed.
This is a new implementation using `python-osc` and Home Assistant's native
action runner. It is not a renamed copy of an existing integration.

Source and releases: [TianyiFanggg/ha-osc-dispatcher](https://github.com/TianyiFanggg/ha-osc-dispatcher).
The repository includes HACS metadata and automated Python, hassfest and HACS
validation. Check the Actions page for the current results. The shared Brands
catalog check is excluded while this remains a custom repository.

Licensed under MIT. Dependency licenses and upstream design credits are
documented in [third-party notices](custom_components/osc_dispatcher/THIRD_PARTY_NOTICES.md).
The integration sends no telemetry. Recent OSC messages and sender addresses
are held in memory for the local monitor; a matched HA event may be retained
by HA according to its recorder configuration. Do not attach private OSC
payloads, credentials or personal entity names to public issues.

