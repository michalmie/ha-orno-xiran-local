"""Mocked HTTPS provisioning, including missing credentials and device isolation."""

import json
import re
from unittest.mock import AsyncMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from custom_components.orno_xiran_local import cloud

WEB = "https://protect-eu.ismartlife.me"


@pytest.fixture(autouse=True)
def mock_owned_http_sessions(aioclient_mock, monkeypatch):
    async def request(_session, *args, **kwargs):
        return await aioclient_mock.match_request(*args, **kwargs)

    monkeypatch.setattr(cloud.aiohttp.ClientSession, "_request", request)


async def test_account_lists_devices_using_gid_not_home_record_id(aioclient_mock):
    public = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    pem = public.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    aioclient_mock.post(
        WEB + "/api/login/token",
        json={"success": True, "result": {"token": "fake", "pbKey": "".join(pem.splitlines()[1:-1])}},
    )
    aioclient_mock.post(
        WEB + "/api/private/email/login",
        json={"success": True, "result": {"uid": "fake_uid", "sid": "fake_sid"}},
        cookies={"fake_cookie": "session_value"},
    )
    aioclient_mock.post(WEB + "/api/new/common/homeList", json={"success": True, "result": [{"id": 1, "gid": 99}]})
    aioclient_mock.post(
        WEB + "/api/new/common/roomList",
        json={"success": True, "result": [{"deviceList": [{"deviceId": "fake_device", "deviceName": "My monitor"}]}]},
    )
    account, candidates = await cloud.async_login_and_list("person@example.invalid", "fake_password", "48", "eu")
    assert candidates == [cloud.CameraCandidate("fake_device", "My monitor")]
    assert aioclient_mock.mock_calls[-1][2] == {"homeId": "99"}
    assert account.sid == "fake_sid"
    assert not hasattr(account, "password") and not hasattr(account, "email")
    assert "fake_sid" not in repr(account)


async def test_selected_device_keys_and_p2p_session_in_post_body(aioclient_mock, credentials):
    account = cloud.ProvisioningSession("test_account_uid", "fake_transient_sid", "eu", {"fake": "cookie"})
    aioclient_mock.post(
        WEB + "/api/jarvis/config",
        json={"success": True, "result": {"id": credentials["device_id"], "localKey": credentials["local_key"]}},
    )
    aioclient_mock.post(
        re.compile(r"https://a1\.tuyaeu\.com/api\.json.*"),
        json={"success": True, "result": {"id": credentials["device_id"], "password": credentials["p2p_password"]}},
    )
    result = await cloud.async_get_credentials(account, credentials["device_id"])
    assert result["p2p_password"] == credentials["p2p_password"]
    assert result["local_key"] == credentials["local_key"]
    _, url, body, _ = aioclient_mock.mock_calls[-1]
    assert "sid" not in url.query and "fake_transient_sid" not in str(url)
    assert body["sid"] == "fake_transient_sid"
    assert json.loads(body["postData"]) == {"devId": credentials["device_id"]}


@pytest.mark.parametrize(
    "rtc,reason", [({}, "missing_credentials"), ({"id": "other_device", "password": "secret"}, "wrong_device")]
)
async def test_incomplete_or_foreign_credentials_are_rejected(credentials, rtc, reason):
    with (
        patch.object(cloud, "_web_post", AsyncMock(return_value={"localKey": credentials["local_key"]})),
        patch.object(cloud, "_native_call", AsyncMock(return_value=rtc)),
        pytest.raises(cloud.ProvisioningError, match=reason),
    ):
        await cloud.async_get_credentials(
            cloud.ProvisioningSession("fake_uid", "fake_sid", "eu"), credentials["device_id"]
        )


async def test_remote_error_message_is_not_exposed(aioclient_mock):
    aioclient_mock.post(
        WEB + "/api/login/token",
        json={"success": False, "errorCode": "USER_PASSWD_WRONG", "errorMsg": "private server details"},
    )
    with pytest.raises(cloud.ProvisioningError, match="invalid_auth") as error:
        await cloud.async_login_and_list("person@example.invalid", "fake_password", "48", "eu")
    assert "private server details" not in str(error.value)
