"""Exercise the opt-in service and one-shot private bridge command transport."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.orno_xiran_local.const import DOMAIN
from custom_components.orno_xiran_local.runtime import XiranRuntime


async def test_default_cannot_send_unlock(hass, credentials):
    runtime = XiranRuntime(hass, "test", credentials)
    with pytest.raises(HomeAssistantError, match="disabled"):
        await runtime.async_unlock()


@pytest.mark.parametrize("reason", [None, "delivery_unknown"])
async def test_unlock_writes_one_command_and_handles_result(hass, credentials, reason):
    runtime = XiranRuntime(hass, "test", {**credentials, "local_unlock": True})
    runtime.available = True
    writes = []

    class Input:
        def write(self, payload):
            command = json.loads(payload)
            writes.append(command)
            hass.loop.call_soon(
                runtime._message, {"type": "command_result", "id": command["id"], "ok": reason is None, "error": reason}
            )

        async def drain(self):
            await asyncio.sleep(0)

    runtime._process = SimpleNamespace(stdin=Input())
    if reason:
        with pytest.raises(HomeAssistantError, match="unconfirmed"):
            await runtime.async_unlock()
    else:
        await runtime.async_unlock()
    assert len(writes) == 1 and writes[0]["action"] == "unlock"
    assert len(writes[0]["id"]) == 32
    assert not runtime._commands


async def test_opening_button_only_exists_after_opt_in(hass, credentials):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=credentials["device_id"], data=credentials, options={"local_unlock": True}
    )
    entry.add_to_hass(hass)
    runtime = XiranRuntime(hass, entry.entry_id, {**credentials, "local_unlock": True})
    runtime.async_start = AsyncMock()
    runtime.async_stop = AsyncMock()
    runtime.async_unlock = AsyncMock()
    runtime._message({"type": "ready", "port": 12345})
    with patch("custom_components.orno_xiran_local.XiranRuntime", return_value=runtime):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    button = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{credentials['device_id']}_open_door")
    assert button
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    runtime.async_unlock.assert_awaited_once()
    assert await hass.config_entries.async_unload(entry.entry_id)
