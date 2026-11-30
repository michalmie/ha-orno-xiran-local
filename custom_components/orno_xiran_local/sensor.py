"""Verified H.264 image dimensions, read from the SPS rather than model fields."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory

from .entity import XiranEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([XiranResolution(entry.runtime_data)])


class XiranResolution(XiranEntity, SensorEntity):
    _attr_translation_key = "resolution"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:aspect-ratio"

    def __init__(self, runtime) -> None:
        super().__init__(runtime, "resolution")

    @property
    def native_value(self) -> str | None:
        if self.runtime.width and self.runtime.height:
            return f"{self.runtime.width}×{self.runtime.height}"
        return None
