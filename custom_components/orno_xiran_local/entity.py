"""Shared metadata and push updates for the device entities."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .runtime import XiranRuntime


class XiranEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: XiranRuntime, suffix: str) -> None:
        super().__init__()
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.data['device_id']}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, runtime.data["device_id"])},
            name=runtime.data.get("name", "ORNO XIRAN"),
            manufacturer="ORNO",
            model="XIRAN",
        )

    @property
    def available(self) -> bool:
        return self.runtime.available

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.runtime.signal, self.async_write_ha_state))
