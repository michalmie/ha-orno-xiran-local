"""Native HA camera backed by the private local RTSP bridge."""

import asyncio
import logging
from pathlib import Path

from homeassistant.components.camera import (
    CONF_DURATION,
    DOMAIN,
    SERVICE_RECORD,
    Camera,
    CameraEntityFeature,
    StreamType,
)
from homeassistant.components.ffmpeg import async_get_image
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, CONF_FILENAME
from homeassistant.core import CoreState, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from . import XiranConfigEntry
from .const import CONF_RECORD_DURATION, CONF_RECORD_ON_RING, DEFAULT_RECORD_DURATION
from .entity import XiranEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry: XiranConfigEntry, async_add_entities) -> None:
    async_add_entities([XiranCamera(entry)])


class XiranCamera(XiranEntity, Camera):
    _attr_translation_key = "camera"
    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_frontend_stream_type = StreamType.HLS

    def __init__(self, entry: XiranConfigEntry) -> None:
        super().__init__(entry.runtime_data, "camera")
        self._entry = entry
        self._ring_recording: asyncio.Task[None] | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._entry.options.get(CONF_RECORD_ON_RING, False):
            self.async_on_remove(async_dispatcher_connect(self.hass, self.runtime.ring_signal, self._record_on_ring))

    @callback
    def _record_on_ring(self) -> None:
        if (
            self.hass.state is not CoreState.running
            or self._entry.state is not ConfigEntryState.LOADED
            or not self.available
            or (self._ring_recording is not None and not self._ring_recording.done())
        ):
            return

        self._ring_recording = self._entry.async_create_background_task(
            self.hass, self._async_record_ring(), "Record ORNO XIRAN doorbell ring"
        )

    async def _async_record_ring(self) -> None:
        media_dirs = self.hass.config.media_dirs
        media_dir = media_dirs.get("local") or next(iter(media_dirs.values()), None)
        if media_dir is None:
            _LOGGER.warning("Cannot record %s without a Home Assistant media directory", self.entity_id)
            return

        timestamp = dt_util.now().strftime("%Y%m%d-%H%M%S-%f")
        camera_name = self.entity_id.removeprefix("camera.")
        filename = Path(media_dir) / f"orno-xiran-{camera_name}-{timestamp}.mp4"
        try:
            await self.hass.services.async_call(
                DOMAIN,
                SERVICE_RECORD,
                {
                    ATTR_ENTITY_ID: self.entity_id,
                    CONF_FILENAME: str(filename),
                    CONF_DURATION: self._entry.options.get(CONF_RECORD_DURATION, DEFAULT_RECORD_DURATION),
                },
                blocking=True,
            )
        except (HomeAssistantError, OSError) as error:
            _LOGGER.warning("Could not record a doorbell clip for %s: %s", self.entity_id, error)

    async def stream_source(self) -> str | None:
        return self.runtime.stream_url

    async def async_camera_image(self, width=None, height=None) -> bytes | None:
        source = self.runtime.stream_url
        if source is None:
            return None
        return await async_get_image(self.hass, source, extra_cmd="-rtsp_transport tcp", width=width, height=height)
