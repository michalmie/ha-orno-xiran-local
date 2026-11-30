"""Connection status stays available even when the camera is offline."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .entity import XiranEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([XiranConnection(entry.runtime_data)])


class XiranConnection(XiranEntity, BinarySensorEntity):
    _attr_translation_key = "connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime) -> None:
        super().__init__(runtime, "connection")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.runtime.available and self.runtime.state == "streaming"
