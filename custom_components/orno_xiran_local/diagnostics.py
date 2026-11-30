"""Diagnostics are deliberately limited to non-sensitive connection metrics."""


async def async_get_config_entry_diagnostics(hass, entry) -> dict:
    return entry.runtime_data.diagnostics()
