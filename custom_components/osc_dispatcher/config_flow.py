"""Configure listeners and trigger mappings with Home Assistant's native UI."""

from __future__ import annotations

import asyncio
import json
import socket
from copy import deepcopy
from typing import Any
from uuid import uuid4

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.script import async_validate_actions_config
from homeassistant.helpers.selector import (
    ActionSelector,
    BooleanSelector,
    NumberSelector,
    SelectSelector,
    TextSelector,
)

from .const import DEFAULT_COOLDOWN_MS, DEFAULT_PORT, DOMAIN, MATCH_MODES, MAX_TRIGGERS, NAME
from .models import validate_sources, validate_trigger


def number(low: int, high: int) -> NumberSelector:
    return NumberSelector({"min": low, "max": high, "step": 1, "mode": "box"})


def listener_schema(values: dict) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required("port", default=values.get("port", DEFAULT_PORT)): number(1024, 65535),
            vol.Optional(
                "allowed_sources", default=values.get("allowed_sources", "")
            ): TextSelector({"multiline": True}),
        }
    )


async def validate_listener(hass, data: dict, current: ConfigEntry | None = None) -> dict[str, str]:
    """Check duplicate ports and actual local bind errors before saving."""
    try:
        validate_sources(data.get("allowed_sources", ""))
    except ValueError:
        return {"allowed_sources": "invalid_sources"}
    port = int(data["port"])
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry is not current and int(entry.options.get("port", entry.data["port"])) == port:
            return {"port": "port_in_use"}
    runtime = hass.data.get(DOMAIN, {}).get(current.entry_id) if current else None
    if runtime and runtime.listening and runtime.port == port:
        return {}
    try:
        transport, _ = await hass.loop.create_datagram_endpoint(
            asyncio.DatagramProtocol,
            local_addr=("0.0.0.0", port),
            family=socket.AF_INET,
        )
        transport.close()
        await asyncio.sleep(0)
    except OSError:
        return {"port": "cannot_bind"}
    return {}


class OSCDispatcherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create an OSC listener; trigger mappings are added via Configure."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = await validate_listener(self.hass, user_input)
            if not errors:
                data = {**user_input, "port": int(user_input["port"])}
                return self.async_create_entry(title=f"{NAME} · {data['port']}", data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=listener_schema(user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry):
        return DispatcherOptionsFlow()


class DispatcherOptionsFlow(OptionsFlow):
    """Add, edit, enable or remove explicit OSC triggers."""

    def __init__(self):
        self._draft: dict[str, Any] = {}
        self._editing: str | None = None
        self._deleting: str | None = None
        self._base_triggers: list[dict] = []
        self._monitor_messages: list[dict] = []

    def _settings(self):
        return {**self.config_entry.data, **self.config_entry.options}

    def _triggers(self):
        return deepcopy(self._settings().get("triggers", []))

    def _runtime(self):
        return self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)

    def _save_triggers(self, triggers):
        if self._triggers() != self._base_triggers:
            return self.async_abort(reason="config_changed")
        return self.async_create_entry(title="", data={**self._settings(), "triggers": triggers})

    async def async_step_init(self, user_input=None):
        options = ["add", "monitor", "listener"]
        if self._triggers():
            options = ["add", "edit", "delete", "monitor", "listener"]
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_listener(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = await validate_listener(self.hass, user_input, self.config_entry)
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        **self._settings(),
                        **user_input,
                        "port": int(user_input["port"]),
                    },
                )
        return self.async_show_form(
            step_id="listener",
            data_schema=listener_schema(user_input or self._settings()),
            errors=errors,
        )

    async def async_step_add(self, user_input=None):
        if len(self._triggers()) >= MAX_TRIGGERS:
            return self.async_abort(reason="too_many_triggers")
        self._editing = None
        self._draft = {}
        self._base_triggers = self._triggers()
        return await self.async_step_trigger()

    def _select_schema(self):
        return vol.Schema(
            {
                vol.Required("trigger_id"): SelectSelector(
                    {
                        "options": [
                            {"value": item["id"], "label": f"{item['name']} · {item['address']}"}
                            for item in self._triggers()
                        ],
                        "mode": "dropdown",
                    }
                )
            }
        )

    async def async_step_edit(self, user_input=None):
        if user_input is not None:
            self._base_triggers = self._triggers()
            self._editing = user_input["trigger_id"]
            self._draft = next(
                (item for item in self._base_triggers if item["id"] == self._editing), {}
            )
            if not self._draft:
                return self.async_abort(reason="config_changed")
            return await self.async_step_trigger()
        return self.async_show_form(step_id="edit", data_schema=self._select_schema())

    async def async_step_trigger(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self._draft = validate_trigger({**self._draft, **user_input})
                return await self.async_step_actions()
            except ValueError as err:
                errors["base"] = str(err)
        values = {
            "name": "",
            "address": "",
            "enabled": True,
            "match": "any",
            "argument_index": 0,
            "expected": "1",
            "cooldown_ms": DEFAULT_COOLDOWN_MS,
            **self._draft,
            **(user_input or {}),
        }
        schema = vol.Schema(
            {
                vol.Required("name", default=values["name"]): TextSelector(),
                vol.Required("address", default=values["address"]): TextSelector(),
                vol.Required("match", default=values["match"]): SelectSelector(
                    {
                        "options": MATCH_MODES,
                        "mode": "dropdown",
                        "translation_key": "match",
                    }
                ),
                vol.Required("argument_index", default=values["argument_index"]): number(0, 63),
                vol.Optional("expected", default=values["expected"]): TextSelector(),
                vol.Required("cooldown_ms", default=values["cooldown_ms"]): number(0, 60000),
                vol.Required("enabled", default=values["enabled"]): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="trigger", data_schema=schema, errors=errors)

    async def async_step_actions(self, user_input=None):
        errors = {}
        if user_input is not None:
            raw = user_input.get("actions", [])
            if not raw:
                errors["base"] = "empty_actions"
            else:
                try:
                    await async_validate_actions_config(self.hass, cv.SCRIPT_SCHEMA(deepcopy(raw)))
                except Exception:
                    errors["base"] = "invalid_actions"
                else:
                    item = {
                        **self._draft,
                        "id": self._editing or uuid4().hex,
                        "actions": deepcopy(raw),
                    }
                    triggers = self._triggers()
                    if self._editing:
                        triggers = [item if old["id"] == self._editing else old for old in triggers]
                    else:
                        triggers.append(item)
                    return self._save_triggers(triggers)
        schema = vol.Schema({vol.Required("actions"): ActionSelector()})
        schema = self.add_suggested_values_to_schema(schema, user_input or self._draft)
        return self.async_show_form(
            step_id="actions",
            data_schema=schema,
            errors=errors,
            description_placeholders={"name": self._draft.get("name", "")},
        )

    async def async_step_delete(self, user_input=None):
        if user_input is not None:
            self._base_triggers = self._triggers()
            self._deleting = user_input["trigger_id"]
            return await self.async_step_delete_confirm()
        return self.async_show_form(step_id="delete", data_schema=self._select_schema())

    async def async_step_delete_confirm(self, user_input=None):
        if user_input is not None:
            if user_input.get("confirm"):
                return self._save_triggers(
                    [item for item in self._triggers() if item["id"] != self._deleting]
                )
            return await self.async_step_init()
        name = next((item["name"] for item in self._triggers() if item["id"] == self._deleting), "")
        return self.async_show_form(
            step_id="delete_confirm",
            data_schema=vol.Schema({vol.Required("confirm", default=False): BooleanSelector()}),
            description_placeholders={"name": name},
        )

    async def async_step_monitor(self, user_input=None):
        if user_input and user_input.get("message", "refresh") != "refresh":
            if len(self._triggers()) >= MAX_TRIGGERS:
                return self.async_abort(reason="too_many_triggers")
            index = int(user_input["message"])
            if not 0 <= index < len(self._monitor_messages):
                return self.async_abort(reason="config_changed")
            message = self._monitor_messages[index]
            self._editing = None
            self._base_triggers = self._triggers()
            self._draft = {"address": message["address"]}
            return await self.async_step_trigger()
        runtime = self._runtime()
        self._monitor_messages = list(reversed(runtime.messages))[:10] if runtime else []
        choices = [{"value": "refresh", "label": "Refresh messages"}]
        for index, message in enumerate(self._monitor_messages):
            label = f"{message['address']} {json.dumps(message['args'], ensure_ascii=True)}"
            choices.append({"value": str(index), "label": label[:180]})
        lines = []
        if runtime:
            lines.append(f"Listening: {runtime.listening} · UDP {runtime.port}")
            lines.append(
                f"Received: {runtime.counts['received']} · Triggered: {runtime.counts['triggered']} · Failed: {runtime.counts['failed']} · Suppressed: {runtime.counts['suppressed']}"
            )
            lines.append("Latest executions:")
            for item in list(runtime.executions)[-5:]:
                lines.append(json.dumps(item, ensure_ascii=True))
        else:
            lines.append("Listener is not running. Check the integration's setup error.")
        # Avoid interpreting any sender-controlled content as Markdown.
        summary = "\n".join(lines).replace("`", "'")
        return self.async_show_form(
            step_id="monitor",
            data_schema=vol.Schema(
                {
                    vol.Required("message", default="refresh"): SelectSelector(
                        {
                            "options": choices,
                            "mode": "dropdown",
                        }
                    )
                }
            ),
            description_placeholders={"summary": summary},
        )
