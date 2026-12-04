import math

import pytest
from conftest import trigger

from custom_components.osc_dispatcher.models import (
    display_value,
    matches,
    parse_expected,
    validate_address,
    validate_sources,
    validate_trigger,
)


@pytest.mark.parametrize(
    "address", ["scene/a", "/", "/scene/*", "/scene/a b", "/a\x00", "/a//b", "/a/", "/场景"]
)
def test_invalid_addresses(address):
    with pytest.raises(ValueError):
        validate_address(address)


def test_exact_addresses_no_prefix_or_case_folding():
    item = trigger()
    assert matches(item, "/scene/evening", [])
    assert not matches(item, "/scene/evening/extra", [])
    assert not matches(item, "/Scene/Evening", [])
    assert not matches(trigger(enabled=False), "/scene/evening", [])


def test_positive_rejects_release_missing_strings_nan():
    item = trigger(match="positive")
    for args in [[], [0], [-1], ["1"], [math.nan], [math.inf]]:
        assert not matches(item, item["address"], args)
    assert matches(item, item["address"], [1])
    assert matches(item, item["address"], [0.5])
    assert matches(item, item["address"], [True])


def test_equal_types_and_argument_index():
    item = trigger(match="equals", argument_index=1, expected="1")
    assert matches(item, item["address"], [42, 1.0])
    assert not matches(item, item["address"], [1])
    assert not matches(item, item["address"], [42, True])
    assert not matches(item, item["address"], [42, "1"])
    assert matches(trigger(match="equals", expected='"go"'), item["address"], ["go"])


@pytest.mark.parametrize("value", ["", "go", "[1]", "{}", "NaN", "Infinity"])
def test_invalid_expected(value):
    with pytest.raises(ValueError):
        parse_expected(value)


def test_validate_input_and_sources():
    assert validate_trigger(trigger(argument_index=1.0))["argument_index"] == 1
    assert validate_sources("192.168.1.3\n\n192.168.1.3") == ["192.168.1.3"]
    with pytest.raises(ValueError):
        validate_sources("not-an-ip")
    with pytest.raises(ValueError):
        validate_trigger(trigger(argument_index=-1))
    with pytest.raises(ValueError):
        validate_trigger(trigger(cooldown_ms=math.inf))
    assert display_value(b"\x00\x01") == {"blob_bytes": 2, "hex": "0001"}
