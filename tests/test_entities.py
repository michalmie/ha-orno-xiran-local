"""Load actual HA platforms, push availability changes, and unload cleanly."""

from unittest.mock import AsyncMock, patch

from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.orno_xiran_local.const import DOMAIN
from custom_components.orno_xiran_local.runtime import XiranRuntime


async def test_entities_follow_native_connection_and_unload(hass, credentials):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=credentials["device_id"], data=credentials)
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, credentials)
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    registry = er.async_get(hass)
    camera = registry.async_get_entity_id("camera", DOMAIN, f"{credentials['device_id']}_camera")
    connection = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{credentials['device_id']}_connection")
    resolution = registry.async_get_entity_id("sensor", DOMAIN, f"{credentials['device_id']}_resolution")
    doorbell = registry.async_get_entity_id("event", DOMAIN, f"{credentials['device_id']}_doorbell")
    assert camera and connection and resolution
    assert doorbell and hass.states.get(doorbell).state == "unavailable"
    assert registry.async_get_entity_id("button", DOMAIN, f"{credentials['device_id']}_open_door") is None
    assert hass.states.get(camera).state == "unavailable"
    assert hass.states.get(connection).state == "off"
    runtime._message({"type": "events_status", "connected": True})
    await hass.async_block_till_done()
    runtime._message({"type": "doorbell", "event_type": "ring"})
    await hass.async_block_till_done()
    event = hass.states.get(doorbell)
    assert event.attributes["event_type"] == "ring"
    assert event.attributes["transport"] == "local"
    assert runtime.ring_count == 1
    runtime._message({"type": "ready", "port": 12345, "version": "test"})
    await hass.async_block_till_done()
    assert hass.states.get(camera).state != "unavailable"
    assert hass.states.get(connection).state == "off"
    runtime._message({"type": "streaming", "width": 1280, "height": 720})
    await hass.async_block_till_done()
    assert hass.states.get(connection).state == "on"
    assert hass.states.get(resolution).state == "1280×720"
    runtime._message({"type": "disconnected"})
    await hass.async_block_till_done()
    assert hass.states.get(camera).state == "unavailable"
    assert hass.states.get(connection).state == "off"
    runtime._message({"type": "standby"})
    await hass.async_block_till_done()
    assert hass.states.get(camera).state != "unavailable"
    assert hass.states.get(connection).state == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    runtime.async_stop.assert_awaited_once()
