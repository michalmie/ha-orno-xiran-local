"""Load actual HA platforms, push availability changes, and unload cleanly."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.camera import Camera
from homeassistant.core import CoreState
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


@pytest.mark.parametrize("enabled", [False, True])
async def test_local_ring_records_only_when_enabled(hass, credentials, tmp_path, enabled):
    options = {"record_on_ring": True, "record_duration": 45} if enabled else {}
    entry = MockConfigEntry(domain=DOMAIN, unique_id=credentials["device_id"], data=credentials, options=options)
    entry.add_to_hass(hass)
    hass.config.media_dirs = {"local": str(tmp_path)}
    hass.set_state(CoreState.running)

    with patch.object(XiranRuntime, "async_start"), patch.object(XiranRuntime, "async_stop"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        runtime = entry.runtime_data
        record_started = asyncio.Event()
        finish_recording = asyncio.Event()

        async def hold_recording(*_args, **_kwargs):
            record_started.set()
            await finish_recording.wait()

        record = AsyncMock(side_effect=hold_recording)
        stream = SimpleNamespace(async_record=record)
        ring = {"type": "doorbell", "event_type": "ring"}
        with patch.object(Camera, "async_create_stream", return_value=stream):
            runtime._message({"type": "ready", "port": 12345})
            runtime._message({"type": "events_status", "connected": True})
            await hass.async_block_till_done(wait_background_tasks=True)
            record.assert_not_called()

            runtime._message(ring)
            if enabled:
                async with asyncio.timeout(3):
                    await record_started.wait()
                runtime._message(ring)
                finish_recording.set()
                await hass.async_block_till_done(wait_background_tasks=True)
                record.assert_awaited_once()
                filename = Path(record.await_args.args[0])
                assert filename.parent == tmp_path
                assert filename.name.startswith("orno-xiran-test_doorphone_live_view-")
                assert filename.suffix == ".mp4"
                assert record.await_args.kwargs == {"duration": 45, "lookback": 0}

                runtime._message(ring)
                await hass.async_block_till_done(wait_background_tasks=True)
                assert record.await_count == 2
                assert record.await_args.args[0] != str(filename)
            else:
                await hass.async_block_till_done(wait_background_tasks=True)
                record.assert_not_called()

            assert await hass.config_entries.async_unload(entry.entry_id)
            runtime._message(ring)
            await hass.async_block_till_done(wait_background_tasks=True)
            assert record.await_count == (2 if enabled else 0)
