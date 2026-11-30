"""Physical doorbell presses received directly over the local Tuya connection."""

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .entity import XiranEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([XiranDoorbell(entry.runtime_data)])


class XiranDoorbell(XiranEntity, EventEntity):
    _attr_translation_key = "doorbell"
    _attr_device_class = EventDeviceClass.DOORBELL
    _attr_event_types = ["ring"]

    def __init__(self, runtime) -> None:
        super().__init__(runtime, "doorbell")

    @property
    def available(self) -> bool:
        return self.runtime.events_connected

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.runtime.ring_signal, self._ring))

    @callback
    def _ring(self) -> None:
        self._trigger_event("ring", {"transport": "local"})
        self.async_write_ha_state()
