import asyncio
import socket
import time

import pytest
from conftest import trigger
from pythonosc.osc_bundle_builder import OscBundleBuilder
from pythonosc.osc_message_builder import OscMessageBuilder

from custom_components.osc_dispatcher.runtime import DispatcherRuntime


def message(address="/scene/evening", args=()):
    builder = OscMessageBuilder(address=address)
    for value in args:
        builder.add_arg(value)
    return builder.build()


async def send(runtime, data):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(data, ("127.0.0.1", runtime.port))
    await asyncio.sleep(0.03)
    await runtime.hass.async_block_till_done()


@pytest.fixture
async def receiver(hass):
    instances = []
    calls = []

    async def record(call):
        calls.append(dict(call.data))

    hass.services.async_register("test", "record", record)

    async def start(triggers=None, **settings):
        runtime = DispatcherRuntime(
            hass,
            "test_entry",
            {
                "port": 0,
                "triggers": triggers if triggers is not None else [trigger()],
                **settings,
            },
        )
        await runtime.start()
        instances.append(runtime)
        return runtime

    yield start, calls
    for runtime in instances:
        await runtime.stop()


async def test_real_udp_runs_native_actions_in_order_and_templates(receiver):
    start, calls = receiver
    runtime = await start(
        [
            trigger(
                actions=[
                    {"action": "test.record", "data": {"label": "artnet on"}},
                    {
                        "action": "test.record",
                        "data": {
                            "label": "{{ trigger.address }}",
                            "value": "{{ trigger.args[0] }}",
                        },
                    },
                ]
            )
        ]
    )
    await send(runtime, message(args=[7]).dgram)
    assert calls == [{"label": "artnet on"}, {"label": "/scene/evening", "value": 7}]
    assert runtime.counts["completed"] == 1


async def test_press_release_and_cooldown(receiver):
    start, calls = receiver
    runtime = await start([trigger(match="positive", cooldown_ms=100)])
    await send(runtime, message(args=[1]).dgram)
    await send(runtime, message(args=[0]).dgram)
    await send(runtime, message(args=[1]).dgram)
    assert len(calls) == 1
    assert runtime.counts["suppressed"] == 1
    await asyncio.sleep(0.08)
    await send(runtime, message(args=[1]).dgram)
    assert len(calls) == 2


async def test_unknown_disabled_and_invalid_packets_do_nothing(receiver):
    start, calls = receiver
    runtime = await start([trigger(enabled=False)])
    await send(runtime, b"bad OSC")
    await send(runtime, message("/unknown").dgram)
    await send(runtime, message().dgram)
    assert not calls
    assert runtime.counts["invalid"] == 1
    assert runtime.counts["received"] == 2


async def test_allowlist(receiver):
    start, calls = receiver
    runtime = await start(allowed_sources="192.0.2.1")
    await send(runtime, message().dgram)
    assert not calls
    assert runtime.counts["blocked"] == 1


async def test_bundle_future_timetag_is_immediate(receiver):
    start, calls = receiver
    runtime = await start([trigger(cooldown_ms=0)])
    bundle = OscBundleBuilder(time.time() + 3600)
    bundle.add_content(message())
    await send(runtime, bundle.build().dgram)
    assert len(calls) == 1


async def test_same_address_can_trigger_two_rules(receiver):
    start, calls = receiver
    runtime = await start([trigger(), trigger(id="other", name="Second")])
    await send(runtime, message().dgram)
    assert len(calls) == 2


async def test_script_error_is_visible_and_receiver_survives(receiver):
    start, calls = receiver
    runtime = await start([trigger(actions=[{"action": "missing.action"}])])
    await send(runtime, message().dgram)
    assert not calls
    assert runtime.counts["failed"] == 1
    assert runtime.executions[-1]["status"] == "failed"
    assert runtime.last_error
    assert runtime.listening


async def test_bounded_history(receiver):
    start, _ = receiver
    runtime = await start([])
    for _ in range(80):
        runtime.receive("/test", [], ("127.0.0.1", 1))
    assert runtime.counts["received"] == 80
    assert len(runtime.messages) == 30


async def test_busy_trigger_is_not_queued_and_shutdown_cancels_actions(receiver):
    start, calls = receiver
    runtime = await start(
        [
            trigger(
                cooldown_ms=0,
                actions=[
                    {"delay": {"seconds": 10}},
                    {"action": "test.record"},
                ],
            )
        ]
    )
    runtime.receive("/scene/evening", [], ("127.0.0.1", 1))
    runtime.receive("/scene/evening", [], ("127.0.0.1", 1))
    await asyncio.sleep(0)
    assert runtime.counts["triggered"] == 1
    assert runtime.counts["suppressed"] == 1
    await runtime.stop()
    assert not calls
    assert not runtime._tasks


async def test_port_release_and_reload(receiver):
    start, calls = receiver
    first = await start()
    port = first.port
    await first.stop()
    second = await start(port=port)
    await send(second, message().dgram)
    assert len(calls) == 1
