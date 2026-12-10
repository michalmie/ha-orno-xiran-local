"""Constants shared by the integration and configuration flow."""

from homeassistant.const import Platform

DOMAIN = "orno_xiran_local"
NAME = "ORNO XIRAN Local"
VERSION = "0.2.0b6"
PLATFORMS = [Platform.CAMERA, Platform.BINARY_SENSOR, Platform.SENSOR, Platform.EVENT, Platform.BUTTON]
CONF_DEVICE_ID = "device_id"
CONF_LOCAL_KEY = "local_key"
CONF_P2P_PASSWORD = "p2p_password"
CONF_UID = "uid"
CONF_PROTOCOL = "protocol"
CONF_AUDIO = "audio"
CONF_LOCAL_UNLOCK = "local_unlock"
CONF_RECORD_ON_RING = "record_on_ring"
CONF_RECORD_DURATION = "record_duration"
CONF_GATE_CLOSED_SENSOR = "gate_closed_sensor"
CONF_GATE_ENABLED = "gate_enabled"
CONF_GATE_INPUT = "gate_input"
CONF_GATE_INPUT_INVERTED = "gate_input_inverted"
CONF_GATE_SOURCE = "gate_source"
CONF_GATE_TARGET = "gate_target"
CONF_GATE_TOGGLE_WITHOUT_SENSOR = "gate_toggle_without_sensor"
GATE_SOURCE_CONTACT = "contact"
GATE_SOURCE_LAN = "lan"
GATE_TARGET_ACTIONS = {"cover": "open_cover", "button": "press", "script": "turn_on", "switch": "toggle"}
CONF_REGION = "region"
CONF_COUNTRY_CODE = "country_code"
DEFAULT_PROTOCOL = "3.3"
DEFAULT_AUDIO = True
DEFAULT_RECORD_DURATION = 30
REGIONS = {
    "eu": ("protect-eu.ismartlife.me", "a1.tuyaeu.com"),
    "us": ("protect-us.ismartlife.me", "a1.tuyaus.com"),
    "cn": ("protect.ismartlife.me", "a1.tuyacn.com"),
    "in": ("protect-in.ismartlife.me", "a1.tuyain.com"),
}
SIGNAL_UPDATED = DOMAIN + "_updated_{}"
SIGNAL_RING = DOMAIN + "_ring_{}"
SIGNAL_GATE_2 = DOMAIN + "_gate_2_{}"
