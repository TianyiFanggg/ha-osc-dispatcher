"""UDP listener and OSC-to-Home-Assistant action dispatcher."""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from collections import defaultdict, deque
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.script import Script, async_validate_actions_config
from homeassistant.helpers.script_variables import ScriptRunVariables
from pythonosc.osc_packet import OscPacket

from .const import (
    DOMAIN,
    EVENT_TRIGGER,
    HISTORY_SIZE,
    MAX_MESSAGES_PER_PACKET,
    MAX_PACKET_BYTES,
    MAX_TRIGGERS,
)
from .models import display_value, matches, validate_address, validate_sources, validate_trigger

_LOGGER = logging.getLogger(__name__)


class ReceiverProtocol(asyncio.DatagramProtocol):
    """Decode messages without waiting on OSC bundle timetags."""

    def __init__(self, runtime: DispatcherRuntime) -> None:
        self.runtime = runtime

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if not self.runtime.listening:
            return
        if self.runtime.allowed_sources and addr[0] not in self.runtime.allowed_sources:
            self.runtime.counts["blocked"] += 1
            return
        if len(data) > MAX_PACKET_BYTES:
            self.runtime.counts["invalid"] += 1
            return
        try:
            messages = OscPacket(data).messages
            if len(messages) > MAX_MESSAGES_PER_PACKET:
                raise ValueError("Too many messages in one packet")
            for item in messages:
                self.runtime.receive(item.message.address, item.message.params, addr)
        except (ValueError, TypeError, IndexError, RecursionError, OverflowError) as err:
            self.runtime.counts["invalid"] += 1
            _LOGGER.debug("Invalid OSC packet: %s", err)
        except Exception as err:  # Parser exceptions differ between packet types.
            self.runtime.counts["invalid"] += 1
            _LOGGER.debug("Cannot parse OSC packet: %s", err)

    def error_received(self, exc: Exception) -> None:
        self.runtime.last_error = str(exc)


class DispatcherRuntime:
    """One UDP listener, with explicit address-to-action trigger mappings."""

    def __init__(self, hass: HomeAssistant, entry_id: str, settings: dict[str, Any]) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.port = int(settings["port"])
        self.allowed_sources = set(validate_sources(settings.get("allowed_sources", "")))
        self.definitions = deepcopy(settings.get("triggers", []))
        self.listening = False
        self.last_error: str | None = None
        self.counts: dict[str, int] = defaultdict(int)
        self.messages: deque[dict[str, Any]] = deque(maxlen=HISTORY_SIZE)
        self.executions: deque[dict[str, Any]] = deque(maxlen=HISTORY_SIZE)
        self.scripts: dict[str, Script] = {}
        self.by_address: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._last_fired: dict[str, float] = {}
        self._busy: set[str] = set()
        self._tasks: set[asyncio.Task] = set()
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self) -> None:
        """Validate all configured actions before accepting any messages."""
        if len(self.definitions) > MAX_TRIGGERS:
            raise ValueError("too_many_triggers")
        for definition in self.definitions:
            trigger = validate_trigger(definition)
            trigger_id = trigger["id"]
            if trigger_id in self.scripts:
                raise ValueError("duplicate_trigger_id")
            raw_actions = trigger.get("actions", [])
            if not raw_actions:
                raise ValueError("empty_actions")
            actions = await async_validate_actions_config(self.hass, cv.SCRIPT_SCHEMA(raw_actions))
            # We own the task/stop lifecycle. A scoped Script avoids accumulating
            # top-level script registrations when an entry is reloaded.
            self.scripts[trigger_id] = Script(
                self.hass,
                actions,
                trigger["name"],
                DOMAIN,
                script_mode="single",
                max_exceeded="SILENT",
                top_level=False,
                logger=_LOGGER,
            )
            self.by_address[trigger["address"]].append(trigger)
        transport, _ = await self.hass.loop.create_datagram_endpoint(
            lambda: ReceiverProtocol(self),
            local_addr=("0.0.0.0", self.port),
            family=socket.AF_INET,
        )
        self._transport = transport
        self.port = transport.get_extra_info("sockname")[1]
        self.listening = True

    async def stop(self) -> None:
        """Close UDP and cancel in-flight action sequences on reload/shutdown."""
        self.listening = False
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for script in self.scripts.values():
            await script.async_stop()
        self._tasks.clear()
        self._busy.clear()
        # Let asyncio release the closed socket before a reload binds the port.
        await asyncio.sleep(0)

    def receive(self, address: str, args: list[Any], source: tuple[str, int]) -> None:
        """Select explicitly configured triggers. Unknown addresses do nothing."""
        if not self.listening:
            return
        validate_address(address)
        now = time.monotonic()
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        self.counts["received"] += 1
        record = {
            "time": timestamp,
            "address": address,
            "args": display_value(args),
            "source": source[0],
            "fired": [],
            "suppressed": [],
        }
        self.messages.append(record)
        for trigger in self.by_address.get(address, []):
            if not matches(trigger, address, args):
                continue
            trigger_id = trigger["id"]
            elapsed = now - self._last_fired.get(trigger_id, float("-inf"))
            if trigger_id in self._busy or elapsed < trigger["cooldown_ms"] / 1000:
                record["suppressed"].append(trigger["name"])
                self.counts["suppressed"] += 1
                continue
            self._last_fired[trigger_id] = now
            self._busy.add(trigger_id)
            self.counts["triggered"] += 1
            record["fired"].append(trigger["name"])
            execution = {
                "time": timestamp,
                "name": trigger["name"],
                "status": "running",
            }
            self.executions.append(execution)
            variables = {
                "platform": DOMAIN,
                "id": trigger_id,
                "name": trigger["name"],
                "address": address,
                "args": args,
                "source_ip": source[0],
                "source_port": source[1],
                "entry_id": self.entry_id,
            }
            context = Context()
            self.hass.bus.async_fire(
                EVENT_TRIGGER,
                {**variables, "args": display_value(args)},
                context=context,
            )
            task = self.hass.async_create_task(
                self._run(trigger_id, variables, context, execution),
                name=f"{DOMAIN}.{trigger_id}",
            )
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _run(
        self, trigger_id: str, variables: dict, context: Context, execution: dict
    ) -> None:
        try:
            scope = ScriptRunVariables.create_top_level({"trigger": variables, "context": context})
            await self.scripts[trigger_id].async_run(scope, context=context)
            execution["status"] = "completed"
            self.counts["completed"] += 1
        except asyncio.CancelledError:
            execution["status"] = "cancelled"
            raise
        except Exception as err:
            self.counts["failed"] += 1
            self.last_error = str(err)[:300]
            execution.update(status="failed", error=self.last_error)
            _LOGGER.error("OSC trigger %s failed: %s", variables["name"], err)
        finally:
            self._busy.discard(trigger_id)
