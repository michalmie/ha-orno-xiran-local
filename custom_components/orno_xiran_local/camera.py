"""Native HA camera backed by the private local RTSP bridge."""

from homeassistant.components.camera import Camera, CameraEntityFeature, StreamType
from homeassistant.components.ffmpeg import async_get_image

from .entity import XiranEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([XiranCamera(entry.runtime_data)])


class XiranCamera(XiranEntity, Camera):
    _attr_translation_key = "camera"
    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_frontend_stream_type = StreamType.HLS

    def __init__(self, runtime) -> None:
        super().__init__(runtime, "camera")

    async def stream_source(self) -> str | None:
        return self.runtime.stream_url

    async def async_camera_image(self, width=None, height=None) -> bytes | None:
        source = self.runtime.stream_url
        if source is None:
            return None
        return await async_get_image(self.hass, source, extra_cmd="-rtsp_transport tcp", width=width, height=height)
