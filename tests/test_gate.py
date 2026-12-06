"""Exercise Gate 2 against a real HA config entry and service registry."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import Context, CoreState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.orno_xiran_local import gate
from custom_components.orno_xiran_local.const import DOMAIN
from custom_components.orno_xiran_local.runtime import XiranRuntime


@pytest.mark.parametrize(
    ("domain", "service", "idle", "pressed"),
    [("cover", "open_cover", "off", "on"), ("button", "press", "off", "on"), ("script", "turn_on", "on", "off")],
)
async def test_external_gate_only_runs_on_fresh_contact(hass, credentials, monkeypatch, domain, service, idle, pressed):
    now = 100.0
    monkeypatch.setattr(gate, "monotonic", lambda: now)
    registry = er.async_get(hass)
    contact_entry = registry.async_get_or_create(
        "binary_sensor", "test", "contact", suggested_object_id="monitor_contact"
    )
    target_entry = registry.async_get_or_create(domain, "test", "gate", suggested_object_id="external_gate")
    contact = contact_entry.entity_id
    target = target_entry.entity_id
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={
            "gate_enabled": True,
            "gate_input": contact_entry.id,
            "gate_target": target_entry.id,
            "gate_input_inverted": idle == "on",
        },
    )
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, credentials)
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()

    hass.set_state(CoreState.starting)
    hass.states.async_set(contact, pressed)
    hass.states.async_set(target, "unknown" if domain == "button" else idle)
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
    calls = async_mock_service(hass, domain, service)
    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.set_state(CoreState.running)
    hass.states.async_set(contact, "unavailable")
    hass.states.async_set(contact, pressed)
    hass.states.async_set(contact, pressed, {"linkquality": 100})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.states.async_set(target, "unavailable")
    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.states.async_set(target, "unknown" if domain == "button" else idle)
    context = Context()
    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed, context=context)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1
    assert calls[0].data == {"entity_id": target}
    assert calls[0].context.parent_id == context.id

    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1

    now += 3
    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 2

    assert await hass.config_entries.async_unload(entry.entry_id)
    now += 3
    hass.states.async_set(contact, idle)
    hass.states.async_set(contact, pressed)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 2


@pytest.mark.parametrize("enabled", [False, True])
async def test_lan_gate_2_preserves_opt_in_and_forwards_only_live_bridge_events(
    hass, credentials, monkeypatch, enabled
):
    now = 100.0
    monkeypatch.setattr(gate, "monotonic", lambda: now)
    target = "cover.driveway"
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={"gate_enabled": enabled, "gate_source": "lan", "gate_target": target},
    )
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, credentials)
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()
    calls = async_mock_service(hass, "cover", "open_cover")
    hass.states.async_set(target, "closed")

    hass.set_state(CoreState.starting)
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
    runtime._message({"type": "events_status", "connected": True})
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.set_state(CoreState.running)
    runtime._message({"type": "events_status", "connected": False})
    runtime._message({"type": "gate_2"})
    runtime._message({"type": "events_status", "connected": True})
    runtime._message({"type": "doorbell", "event_type": "ring"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    runtime._message({"type": "gate_2"})
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == int(enabled)
    if enabled:
        assert calls[0].data == {"entity_id": target}

    assert await hass.config_entries.async_unload(entry.entry_id)
    now += 3
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == int(enabled)


async def test_lan_gate_switch_only_toggles_with_confirmed_closed_position(hass, credentials, monkeypatch):
    now = 100.0
    monkeypatch.setattr(gate, "monotonic", lambda: now)
    target = "switch.driveway"
    sensor = "binary_sensor.driveway_contact"
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={"gate_enabled": True, "gate_source": "lan", "gate_target": target, "gate_closed_sensor": sensor},
    )
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, credentials)
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()
    calls = async_mock_service(hass, "switch", "toggle")
    hass.states.async_set(target, "on")
    hass.set_state(CoreState.running)
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
    runtime._message({"type": "events_status", "connected": True})

    runtime._message({"type": "gate_2"})
    for state in ("on", "unknown", "unavailable"):
        hass.states.async_set(sensor, state)
        runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.states.async_set(sensor, "off")
    hass.states.async_set(target, "unknown")
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.states.async_set(target, "on")
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1
    assert calls[0].data == {"entity_id": target}

    now += 5
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1

    now += 6
    hass.states.async_set(sensor, "on")
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1

    hass.states.async_set(sensor, "off")
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 2


async def test_lan_gate_switch_with_position_check_disabled_keeps_cooldown(hass, credentials, monkeypatch):
    now = 100.0
    monkeypatch.setattr(gate, "monotonic", lambda: now)
    target = "switch.driveway"
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={"gate_enabled": True, "gate_source": "lan", "gate_target": target, "gate_toggle_without_sensor": True},
    )
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, credentials)
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()
    calls = async_mock_service(hass, "switch", "toggle")
    hass.states.async_set(target, "unavailable")
    hass.set_state(CoreState.running)
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
    runtime._message({"type": "events_status", "connected": True})

    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls

    hass.states.async_set(target, "on")
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1
    assert calls[0].data == {"entity_id": target}

    now += 5
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1

    now += 6
    runtime._message({"type": "gate_2"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 2
