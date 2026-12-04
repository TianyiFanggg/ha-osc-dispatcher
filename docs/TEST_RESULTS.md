# Validation record — v0.1.0

Date: 2026-12-04.

Environment: Home Assistant Core 2026.2.3, CPython 3.13.18,
python-osc 1.10.2, Linux.

- `ruff check .`: passed.
- `ruff format --check .`: passed.
- `pytest -q`: **39 passed**, one upstream aiohttp deprecation warning.

The tests use real local UDP sockets and Home Assistant's actual Script runner.
Covered behavior:

- Concrete address validation, case sensitivity and disabled mappings.
- No-argument triggers, button press/release matching and typed argument equality.
- Native action execution in order and trigger variables in action templates.
- Cooldown, overlapping execution suppression and bounded message history.
- Unknown addresses, malformed packets and sender filtering.
- Immediate handling of a future-timestamped OSC bundle.
- More than one trigger mapped to the same address.
- Action failure reporting without stopping the receiver.
- Cancellation of active sequences during shutdown and port reuse after reload.
- Native config-flow creation, add/edit/delete, listener settings preservation,
  occupied ports, stale edit detection and address learning from a fixed snapshot.
- Integration setup/unload, manifest/translation packaging and discovery through
  Home Assistant's integration loader and real config flow manager.

The user's Home Assistant instance and physical lights were not accessed.
No deployment, HACS publication or browser validation of the native UI occurred.
Compatibility with other Home Assistant versions is not yet verified.
