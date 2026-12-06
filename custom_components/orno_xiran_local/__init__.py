"""ORNO XIRAN Local: device credentials at setup, LAN-only media at runtime."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

from .const import PLATFORMS
from .gate import async_setup_gate_input
from .runtime import BridgeError, XiranRuntime

type XiranConfigEntry = ConfigEntry[XiranRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: XiranConfigEntry) -> bool:
    runtime = XiranRuntime(hass, entry.entry_id, {**entry.data, **entry.options})
    try:
        await runtime.async_start()
    except BridgeError as error:
        if error.reason in {"unsupported_platform", "binary_missing", "binary_checksum", "invalid_host"}:
            raise ConfigEntryError(error.reason) from error
        raise ConfigEntryNotReady("Local bridge could not start") from error
    entry.runtime_data = runtime
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    async def stop_bridge(_event: Event) -> None:
        await runtime.async_stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop_bridge))
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        async_setup_gate_input(hass, entry)
    except Exception:
        await runtime.async_stop()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: XiranConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_reload_entry(hass: HomeAssistant, entry: XiranConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
