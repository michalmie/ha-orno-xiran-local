"""One-time Tuya Smart provisioning. Never imported by the LAN receiver.

Public application signing material is from tuya-uncover (CC0) and
nalajcie/tuya-sign-hacking. It identifies Tuya Smart, not an individual user.
Account passwords and SID/cookies exist only during the configuration flow.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field

import aiohttp
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from yarl import URL

from .const import REGIONS

# Public, shared application identity. These are not user credentials.
_CLIENT_ID = "3fjrekuxank9eaej3gcx"
_SIGNING_KEY = (
    "93:21:9F:C2:73:E2:20:0F:4A:DE:E5:F7:19:1D:C6:56:BA:2A:2D:7B:2F:F5:D2:4C:D5:5C:4B:61:55:00:1E:40"
    "_vay9g59g9g99qf3rtqptmc3emhkanwkx_aq7xvqcyqcnegvew793pqjmhv77rneqc"
)
_ALLOWED_APIS = frozenset({"smartlife.m.rtc.config.get"})


class ProvisioningError(Exception):
    """A sanitized provisioning failure, safe to show in the config flow."""

    def __init__(self, reason: str = "cannot_connect") -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(slots=True)
class ProvisioningSession:
    """Transient account session; never written to a ConfigEntry."""

    uid: str
    sid: str = field(repr=False)
    region: str
    cookies: dict[str, str] = field(default_factory=dict, repr=False)


@dataclass(slots=True)
class CameraCandidate:
    """The minimum metadata needed for the device picker."""

    device_id: str
    name: str


def _result(envelope: dict):
    if not envelope.get("success"):
        code = str(envelope.get("errorCode", ""))
        if "PASSWD" in code or code in {"USER_NOT_EXIST", "USER_SESSION_INVALID"}:
            raise ProvisioningError("invalid_auth")
        if "MFA" in code or "VERIFY" in code:
            raise ProvisioningError("mfa_required")
        raise ProvisioningError()
    return envelope.get("result")


async def _web_post(http: aiohttp.ClientSession, host: str, path: str, data: dict | None = None):
    try:
        async with (
            asyncio.timeout(20),
            http.post(
                f"https://{host}{path}",
                json=data,
                headers={"Origin": f"https://{host}", "Content-Type": "application/json"},
                allow_redirects=False,
            ) as response,
        ):
            response.raise_for_status()
            return _result(await response.json(content_type=None))
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as error:
        raise ProvisioningError() from error


def sign_parameters(params: dict[str, str]) -> str:
    """Sign the legacy mobile API form; MD5 is prescribed by Tuya's wire format."""
    fields = dict(params)
    if "postData" in fields:
        digest = hashlib.md5(fields["postData"].encode(), usedforsecurity=False).hexdigest()
        fields["postData"] = digest[8:16] + digest[:8] + digest[24:32] + digest[16:24]
    canonical = "||".join(f"{key}={fields[key]}" for key in sorted(fields))
    return hmac.new(_SIGNING_KEY.encode(), canonical.encode(), hashlib.sha256).hexdigest()


async def _native_call(http: aiohttp.ClientSession, account: ProvisioningSession, action: str, device_id: str):
    if action not in _ALLOWED_APIS:
        raise ProvisioningError("unsupported_api")
    params = {
        "a": action,
        "clientId": _CLIENT_ID,
        "v": "1.0",
        "time": str(int(time.time())),
        "sid": account.sid,
        "postData": json.dumps({"devId": device_id}, separators=(",", ":")),
    }
    params["sign"] = sign_parameters(params)
    body = {key: params.pop(key) for key in ("sid", "postData")}
    try:
        # SID stays in the POST body, never in a URL or exception's request URL.
        async with (
            asyncio.timeout(20),
            http.post(
                f"https://{REGIONS[account.region][1]}/api.json",
                params=params,
                data=body,
                headers={"User-Agent": "TY-UA=APP/Android/1.1.6/SDK/null"},
                allow_redirects=False,
            ) as response,
        ):
            response.raise_for_status()
            return _result(await response.json(content_type=None))
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        raise ProvisioningError() from error


async def async_login_and_list(
    email: str, password: str, country_code: str, region: str
) -> tuple[ProvisioningSession, list[CameraCandidate]]:
    """Authenticate once and list cameras; retain no email or password."""
    if region not in REGIONS:
        raise ProvisioningError("unsupported_region")
    host = REGIONS[region][0]
    async with aiohttp.ClientSession() as http:
        token = await _web_post(
            http, host, "/api/login/token", {"countryCode": country_code, "username": email, "isUid": False}
        )
        try:
            public_key = serialization.load_pem_public_key(
                ("-----BEGIN PUBLIC KEY-----\n" + token["pbKey"] + "\n-----END PUBLIC KEY-----").encode()
            )
            digest = hashlib.md5(password.encode(), usedforsecurity=False).hexdigest().encode()
            encrypted = public_key.encrypt(digest, padding.PKCS1v15()).hex()
        except (KeyError, TypeError, ValueError) as error:
            raise ProvisioningError() from error
        account = await _web_post(
            http,
            host,
            "/api/private/email/login",
            {
                "countryCode": country_code,
                "email": email,
                "passwd": encrypted,
                "token": token["token"],
                "ifencrypt": 1,
                "options": '{"group":1}',
            },
        )
        try:
            session = ProvisioningSession(uid=account["uid"], sid=account["sid"], region=region)
        except (KeyError, TypeError) as error:
            raise ProvisioningError() from error
        homes = await _web_post(http, host, "/api/new/common/homeList")
        found = {}
        for home in homes or []:
            home_id = home.get("gid", home.get("groupId", home.get("id")))
            if home_id is None:
                continue
            rooms = await _web_post(http, host, "/api/new/common/roomList", {"homeId": str(home_id)})
            for room in rooms or []:
                for device in room.get("deviceList", []):
                    device_id = device.get("deviceId")
                    if isinstance(device_id, str) and device_id:
                        found[device_id] = CameraCandidate(device_id, device.get("deviceName") or "Video doorphone")
        session.cookies = {cookie.key: cookie.value for cookie in http.cookie_jar}
        return session, list(found.values())


async def async_get_credentials(account: ProvisioningSession, device_id: str) -> dict[str, str]:
    """Read only the selected device's local key and native P2P password."""
    host = REGIONS[account.region][0]
    jar = aiohttp.CookieJar()
    jar.update_cookies(account.cookies, response_url=URL(f"https://{host}"))
    async with aiohttp.ClientSession(cookie_jar=jar) as http:
        device = await _web_post(
            http, host, "/api/jarvis/config", {"devId": device_id, "clientTraceId": secrets.token_hex(16)}
        )
        rtc = await _native_call(http, account, "smartlife.m.rtc.config.get", device_id)
    if not isinstance(device, dict) or not isinstance(rtc, dict):
        raise ProvisioningError("missing_credentials")
    if rtc.get("id", device_id) != device_id or device.get("id", device_id) != device_id:
        raise ProvisioningError("wrong_device")
    local_key, p2p = device.get("localKey"), rtc.get("password")
    if not isinstance(local_key, str) or len(local_key.encode()) != 16 or not isinstance(p2p, str) or not p2p:
        raise ProvisioningError("missing_credentials")
    return {"device_id": device_id, "uid": account.uid, "local_key": local_key, "p2p_password": p2p}
