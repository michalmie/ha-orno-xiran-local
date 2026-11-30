"""Opt-in local accessory-lock trigger, without an invented physical lock state."""

from homeassistant.components.button import ButtonEntity

from .const import CONF_LOCAL_UNLOCK
from .entity import XiranEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    if entry.runtime_data.data.get(CONF_LOCAL_UNLOCK, False):
        async_add_entities([XiranOpenDoor(entry.runtime_data)])


class XiranOpenDoor(XiranEntity, ButtonEntity):
    _attr_translation_key = "open_door"
    _attr_icon = "mdi:door-open"

    def __init__(self, runtime) -> None:
        super().__init__(runtime, "open_door")

    async def async_press(self) -> None:
        await self.runtime.async_unlock()
