"""LAN restrictions, packaged binary integrity, and metadata-only diagnostics."""

import asyncio
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.orno_xiran_local.runtime import (
    BridgeError,
    XiranRuntime,
    async_resolve_host,
    bridge_config,
    resolve_binary,
)


@pytest.mark.parametrize("host", ["8.8.8.8", "127.0.0.1", "0.0.0.0", "224.0.0.1"])
async def test_reject_public_and_non_device_hosts(host):
    with (
        patch("asyncio.base_events.BaseEventLoop.getaddrinfo", AsyncMock(return_value=[(2, 1, 6, "", (host, 6668))])),
        pytest.raises(BridgeError, match="invalid_host"),
    ):
        await async_resolve_host(host)


async def test_private_dns_resolution():
    with patch(
        "asyncio.base_events.BaseEventLoop.getaddrinfo", AsyncMock(return_value=[(2, 1, 6, "", ("192.168.8.20", 6668))])
    ):
        assert await async_resolve_host("monitor.local") == "192.168.8.20"


def test_no_account_or_cloud_configuration_in_sidecar(credentials):
    data = {
        **credentials,
        "email": "person@example.invalid",
        "password": "fake_account_password",
        "sid": "fake_account_sid",
        "region": "eu",
    }
    payload = bridge_config(data)
    assert set(payload) == {
        "host",
        "device_id",
        "local_key",
        "p2p_password",
        "uid",
        "protocol",
        "audio",
        "token",
        "events",
        "unlock",
    }
    assert len(payload["token"]) == 32
    assert payload["unlock"] is False
    assert payload["p2p_password"] == credentials["p2p_password"]


def test_binary_integrity(tmp_path):
    relative = "bin/linux_amd64/xiran-bridge"
    binary = tmp_path / relative
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"fake executable fixture")
    (tmp_path / "checksums.json").write_text(json.dumps({relative: hashlib.sha256(binary.read_bytes()).hexdigest()}))
    with patch("platform.system", return_value="Linux"), patch("platform.machine", return_value="x86_64"):
        assert resolve_binary(tmp_path) == binary
        binary.write_bytes(b"corrupted")
        with pytest.raises(BridgeError, match="binary_checksum"):
            resolve_binary(tmp_path)


def test_diagnostics_and_bridge_messages_do_not_expose_credentials(hass, credentials):
    runtime = XiranRuntime(hass, "test_entry", credentials)
    runtime._message({"type": "ready", "port": 45678, "version": "0.1.0"})
    assert runtime.available and runtime.state == "standby"
    assert runtime.stream_url is not None
    runtime._message({"type": "streaming", "width": 1920, "height": 1080})
    assert runtime.available
    assert runtime.stream_url.startswith("rtsp://127.0.0.1:45678/")
    report = json.dumps(runtime.diagnostics())
    for secret in (
        credentials["device_id"],
        credentials["host"],
        credentials["local_key"],
        credentials["p2p_password"],
        credentials["uid"],
        runtime._token,
    ):
        assert secret not in report
    runtime._message({"type": "disconnected"})
    assert runtime.stream_url is None
    runtime._message({"type": "standby"})
    assert runtime.available and runtime.stream_url is not None


async def test_process_uses_stdin_and_stops_on_unload(hass, credentials):
    class FakeStdin:
        payload = b""

        def write(self, payload):
            self.payload += payload

        async def drain(self):
            pass

        def close(self):
            process.returncode = 0
            process.stdout.feed_eof()
            finished.set()

    class FakeProcess:
        returncode = None
        stdin = FakeStdin()
        stdout = asyncio.StreamReader()

        async def wait(self):
            await finished.wait()
            return self.returncode

    finished = asyncio.Event()
    process = FakeProcess()
    process.stdout.feed_data(b'{"type":"ready","port":12345,"version":"test"}\n')
    process.stdout.feed_data(b'{"type":"streaming","width":1280,"height":720}\n')
    runtime = XiranRuntime(hass, "test_entry", credentials)
    with (
        patch("custom_components.orno_xiran_local.runtime.resolve_binary", return_value=Path("/fake/bridge")),
        patch(
            "custom_components.orno_xiran_local.runtime.async_resolve_host", AsyncMock(return_value=credentials["host"])
        ),
        patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)) as spawn,
        patch("custom_components.orno_xiran_local.runtime.get_ffmpeg_manager", return_value=Mock(binary="ffmpeg")),
    ):
        await runtime.async_start()
        assert runtime.available
        assert spawn.call_args.args == ("/fake/bridge",)
        assert json.loads(process.stdin.payload)["p2p_password"] == credentials["p2p_password"]
        await runtime.async_stop()
    assert finished.is_set()
    assert not runtime.available and runtime.stream_url is None
    assert runtime._process is None and runtime._task is None
