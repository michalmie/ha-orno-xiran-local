"""Passive Tuya discovery, used only to suggest the monitor's current LAN IP."""

import asyncio
import binascii
import hashlib
import ipaddress
import json
import socket
import struct

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# Tuya's public discovery key; this is not a per-device credential.
_DISCOVERY_KEY = hashlib.md5(b"yGAdlopoPVldABfn", usedforsecurity=False).digest()


def discovery_device(data: bytes) -> str | None:
    if len(data) < 24 or data[:4] != b"\x00\x00\x55\xaa":
        return None
    length = struct.unpack(">I", data[12:16])[0]
    if length < 8 or length > 4096 or len(data) < 16 + length:
        return None
    checksum, suffix = struct.unpack(">II", data[16 + length - 8 : 16 + length])
    if suffix != 0xAA55 or checksum != binascii.crc32(data[: 16 + length - 8]) & 0xFFFFFFFF:
        return None
    payload = data[16 : 16 + length - 8]
    for offset in (0, 4, 15, 19):
        candidate = payload[offset:]
        if not candidate:
            continue
        variants = [candidate]
        if len(candidate) % 16 == 0:
            decrypt = Cipher(algorithms.AES(_DISCOVERY_KEY), modes.ECB()).decryptor()
            unpad = padding.PKCS7(128).unpadder()
            try:
                plain = decrypt.update(candidate) + decrypt.finalize()
                variants.append(unpad.update(plain) + unpad.finalize())
            except ValueError:
                pass
        for raw in variants:
            try:
                obj = json.loads(raw)
            except ValueError, UnicodeDecodeError:
                continue
            if isinstance(obj, dict):
                device_id = obj.get("gwId", obj.get("devId"))
                if isinstance(device_id, str):
                    return device_id
    return None


async def async_discover_host(device_id: str, timeout: float = 7) -> str | None:
    loop = asyncio.get_running_loop()
    found = loop.create_future()
    transports = []

    class Listener(asyncio.DatagramProtocol):
        def datagram_received(self, data, address):
            if found.done() or discovery_device(data) != device_id:
                return
            try:
                ip = ipaddress.ip_address(address[0])
            except ValueError:
                return
            if ip.version == 4 and (ip.is_private or ip.is_link_local) and not ip.is_loopback:
                found.set_result(str(ip))

    try:
        for port in (6667, 6666):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.setblocking(False)
                sock.bind(("0.0.0.0", port))
                transport, _ = await loop.create_datagram_endpoint(Listener, sock=sock)
                transports.append(transport)
            except OSError:
                sock.close()
        if transports:
            try:
                async with asyncio.timeout(timeout):
                    return await found
            except TimeoutError:
                pass
    finally:
        for transport in transports:
            transport.close()
    return None
