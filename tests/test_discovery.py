"""Discovery validates framing and uses only device identity, never advertised IP."""

import binascii
import json
import struct

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from custom_components.orno_xiran_local.discovery import _DISCOVERY_KEY, discovery_device


def test_encrypted_discovery_and_corruption():
    raw = json.dumps({"gwId": "test_device_0000000001", "ip": "192.168.8.99"}).encode()
    pad = padding.PKCS7(128).padder()
    padded = pad.update(raw) + pad.finalize()
    encrypt = Cipher(algorithms.AES(_DISCOVERY_KEY), modes.ECB()).encryptor()
    body = encrypt.update(padded) + encrypt.finalize()
    frame = struct.pack(">IIII", 0x55AA, 1, 19, len(body) + 8) + body
    frame += struct.pack(">II", binascii.crc32(frame) & 0xFFFFFFFF, 0xAA55)
    assert discovery_device(frame) == "test_device_0000000001"
    assert discovery_device(frame[:-1] + b"\x00") is None
    assert discovery_device(b"not a Tuya broadcast") is None
