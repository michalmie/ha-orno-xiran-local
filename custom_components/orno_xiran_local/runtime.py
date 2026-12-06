"""Manage the packaged, LAN-only bridge and its private loopback RTSP URL."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import platform
import secrets
import socket
from contextlib import suppress
from pathlib import Path

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    CONF_AUDIO,
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_LOCAL_UNLOCK,
    CONF_P2P_PASSWORD,
    CONF_PROTOCOL,
    CONF_UID,
    SIGNAL_GATE_2,
    SIGNAL_RING,
    SIGNAL_UPDATED,
)


class BridgeError(Exception):
    """A bridge failure with a fixed, non-sensitive reason code."""

    def __init__(self, reason: str = "cannot_connect") -> None:
        self.reason = reason
        super().__init__(reason)


def resolve_binary(root: Path | None = None) -> Path:
    """Verify the bundled executable before use; no runtime downloads."""
    machine = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine())
    if platform.system() != "Linux" or machine is None:
        raise BridgeError("unsupported_platform")
    root = root or Path(__file__).parent
    relative = f"bin/linux_{machine}/xiran-bridge"
    binary = root / relative
    try:
        expected = json.loads((root / "checksums.json").read_text())[relative]
        actual = hashlib.sha256(binary.read_bytes()).hexdigest()
        if not secrets.compare_digest(expected, actual):
            raise BridgeError("binary_checksum")
        binary.chmod(0o700)
    except (OSError, ValueError, KeyError) as error:
        raise BridgeError("binary_missing") from error
    return binary


async def async_resolve_host(host: str) -> str:
    """Allow only a private/link-local IPv4 endpoint, never a public relay."""
    try:
        addresses = await asyncio.get_running_loop().getaddrinfo(host.strip(), 6668, family=socket.AF_INET)
    except OSError as error:
        raise BridgeError("cannot_connect") from error
    for item in addresses:
        address = ipaddress.ip_address(item[4][0])
        if (address.is_private or address.is_link_local) and not (
            address.is_loopback or address.is_multicast or address.is_unspecified
        ):
            return str(address)
    raise BridgeError("invalid_host")


def bridge_config(data: dict, *, token: str | None = None) -> dict:
    """Only device credentials go to the sidecar, over stdin."""
    return {
        key: data[key]
        for key in (
            "host",
            CONF_DEVICE_ID,
            CONF_LOCAL_KEY,
            CONF_P2P_PASSWORD,
            CONF_UID,
            CONF_PROTOCOL,
        )
    } | {
        "token": token or secrets.token_hex(16),
        "audio": data.get(CONF_AUDIO, True),
        "events": True,
        "unlock": data.get(CONF_LOCAL_UNLOCK, False),
    }


async def _stop_process(process: asyncio.subprocess.Process) -> None:
    if process.stdin is not None:
        process.stdin.close()
    if process.returncode is not None:
        return
    try:
        async with asyncio.timeout(5):
            await process.wait()
            return
    except TimeoutError:
        pass
    if process.returncode is None:
        process.terminate()
    try:
        async with asyncio.timeout(3):
            await process.wait()
    except TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.wait()


async def async_validate_credentials(hass: HomeAssistant, data: dict) -> dict:
    """A real handshake must produce a parsed H.264 SPS/PPS before setup succeeds."""
    if len(data.get(CONF_LOCAL_KEY, "").encode()) != 16 or not data.get(CONF_P2P_PASSWORD) or not data.get(CONF_UID):
        raise BridgeError("invalid_credentials")
    validated = dict(data)
    validated["host"] = await async_resolve_host(data["host"])
    binary = await hass.async_add_executor_job(resolve_binary)
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            str(binary),
            "--probe",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        payload = (json.dumps(bridge_config(validated)) + "\n").encode()
        async with asyncio.timeout(30):
            output, _ = await process.communicate(payload)
        for line in output.splitlines():
            if len(line) > 4096:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("type") == "streaming" and process.returncode == 0:
                return validated
        raise BridgeError("no_video")
    except (OSError, TimeoutError) as error:
        raise BridgeError() from error
    finally:
        if process is not None:
            await _stop_process(process)


class XiranRuntime:
    """One supervised process and one native connection per configured device."""

    def __init__(self, hass: HomeAssistant, entry_id: str, data: dict) -> None:
        self.hass, self.entry_id, self.data = hass, entry_id, dict(data)
        self.signal = SIGNAL_UPDATED.format(entry_id)
        self.ring_signal = SIGNAL_RING.format(entry_id)
        self.gate_2_signal = SIGNAL_GATE_2.format(entry_id)
        self.events_connected = False
        self.ring_count = 0
        self.gate_2_count = 0
        self.available = False
        self.state = "connecting"
        self.width = self.height = 0
        self.video_packets = self.audio_samples = 0
        self.bridge_version = None
        self._port: int | None = None
        self._token = secrets.token_hex(16)
        self._process: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None
        self._ready = asyncio.Event()
        self._stopping = False
        self._commands: dict[str, asyncio.Future] = {}
        self._unlock_lock = asyncio.Lock()

    @property
    def stream_url(self) -> str | None:
        if not self.available or self._port is None:
            return None
        return f"rtsp://127.0.0.1:{self._port}/{self._token}"

    def _updated(self) -> None:
        async_dispatcher_send(self.hass, self.signal)

    async def async_start(self) -> None:
        binary = await self.hass.async_add_executor_job(resolve_binary)
        self.data["host"] = await async_resolve_host(self.data["host"])
        self._task = self.hass.async_create_background_task(
            self._run(binary), f"ORNO XIRAN bridge {self.entry_id}", eager_start=False
        )
        try:
            async with asyncio.timeout(10):
                await self._ready.wait()
        except TimeoutError as error:
            await self.async_stop()
            raise BridgeError() from error

    def _message(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "command_result":
            request_id = message.get("id")
            if (
                isinstance(request_id, str)
                and (future := self._commands.get(request_id)) is not None
                and not future.done()
            ):
                reason = None if message.get("ok") is True else message.get("error")
                if reason not in (None, "disabled", "busy", "unsupported_protocol", "cannot_connect", "rejected"):
                    reason = "delivery_unknown"
                future.set_result(reason)
            return
        if kind == "events_status":
            self.events_connected = message.get("connected") is True
        elif kind == "doorbell" and message.get("event_type") == "ring":
            self.ring_count += 1
            async_dispatcher_send(self.hass, self.ring_signal)
        elif kind == "gate_2" and self.events_connected:
            self.gate_2_count += 1
            async_dispatcher_send(self.hass, self.gate_2_signal)
        elif kind == "ready":
            port = message.get("port")
            if isinstance(port, int) and 0 < port < 65536:
                self._port = port
                self.bridge_version = str(message.get("version", ""))[:32]
                self.available, self.state = True, "standby"
                self._ready.set()
        elif kind == "standby":
            self.available, self.state = True, "standby"
        elif kind == "streaming":
            self.available, self.state = True, "streaming"
        elif kind in {"disconnected", "error"}:
            self.available, self.state = False, "reconnecting"
        if kind in {"streaming", "stats"}:
            for key in ("width", "height", "video_packets", "audio_samples"):
                value = message.get(key)
                if isinstance(value, int) and 0 <= value <= 2**63:
                    setattr(self, key, value)
        self._updated()

    async def _run(self, binary: Path) -> None:
        delay = 2
        while not self._stopping:
            try:
                self._process = await asyncio.create_subprocess_exec(
                    str(binary),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    limit=65536,
                )
                config = bridge_config(self.data, token=self._token)
                config["ffmpeg"] = get_ffmpeg_manager(self.hass).binary
                self._process.stdin.write((json.dumps(config) + "\n").encode())
                await self._process.stdin.drain()
                async for line in self._process.stdout:
                    if self._stopping:
                        break
                    if len(line) > 4096:
                        continue
                    try:
                        message = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(message, dict):
                        self._message(message)
                await self._process.wait()
            except OSError, ValueError:
                pass
            finally:
                for future in self._commands.values():
                    if not future.done():
                        future.set_result("delivery_unknown")
                self.available, self.state = False, "offline"
                self.events_connected = False
                self._port = None
                self._updated()
                if self._process is not None:
                    await _stop_process(self._process)
                    self._process = None
            if not self._stopping:
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)

    async def async_stop(self) -> None:
        self._stopping = True
        if self._process is not None:
            await _stop_process(self._process)
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.available, self.state = False, "offline"
        self.events_connected = False

    async def async_unlock(self) -> None:
        """Issue one explicit opening request; never retry uncertain delivery."""
        if not self.data.get(CONF_LOCAL_UNLOCK, False):
            raise HomeAssistantError("Local door opening is disabled.")
        if not self.available or self._process is None or self._process.stdin is None:
            raise HomeAssistantError("The local receiver is unavailable.")
        if self._unlock_lock.locked():
            raise HomeAssistantError("A door-opening request is already in progress.")
        async with self._unlock_lock:
            request_id = secrets.token_hex(16)
            future = self.hass.loop.create_future()
            self._commands[request_id] = future
            reason = "delivery_unknown"
            try:
                self._process.stdin.write((json.dumps({"id": request_id, "action": "unlock"}) + "\n").encode())
                await self._process.stdin.drain()
                async with asyncio.timeout(15):
                    reason = await asyncio.shield(future)
            except OSError, TimeoutError:
                reason = "delivery_unknown"
            finally:
                self._commands.pop(request_id, None)
                if not future.done():
                    future.cancel()
            if reason is not None:
                messages = {
                    "disabled": "Local door opening is disabled.",
                    "busy": "Please wait before requesting another opening.",
                    "unsupported_protocol": "Local door opening currently supports protocol 3.3 only.",
                    "cannot_connect": "Cannot connect to the doorphone.",
                    "rejected": "The doorphone rejected the opening request.",
                }
                raise HomeAssistantError(
                    messages.get(reason, "Opening delivery is unconfirmed. Check the door before trying again.")
                )

    def diagnostics(self) -> dict:
        """An allowlist: no credentials, device IDs, IPs, tokens or stream URLs."""
        return {
            "state": self.state,
            "available": self.available,
            "bridge_version": self.bridge_version,
            "width": self.width,
            "height": self.height,
            "video_packets": self.video_packets,
            "audio_samples": self.audio_samples,
            "events_connected": self.events_connected,
            "ring_count": self.ring_count,
            "gate_2_count": self.gate_2_count,
        }
