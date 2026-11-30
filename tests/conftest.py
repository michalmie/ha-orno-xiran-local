"""Real Home Assistant test fixtures; all credentials are deliberately fake."""

import pytest

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def enable_integration(enable_custom_integrations):
    yield


@pytest.fixture
def credentials():
    return {
        "name": "Test doorphone",
        "host": "192.168.8.20",
        "device_id": "test_device_0000000001",
        "local_key": "0123456789abcdef",
        "p2p_password": "fakeP2Ppw",
        "uid": "test_account_uid",
        "protocol": "3.3",
        "audio": True,
    }
