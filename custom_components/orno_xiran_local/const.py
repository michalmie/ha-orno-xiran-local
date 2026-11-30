"""Constants shared by the integration and configuration flow."""

from homeassistant.const import Platform

DOMAIN = "orno_xiran_local"
NAME = "ORNO XIRAN Local"
VERSION = "0.1.0"
PLATFORMS = [Platform.CAMERA, Platform.BINARY_SENSOR, Platform.SENSOR]
CONF_DEVICE_ID = "device_id"
CONF_LOCAL_KEY = "local_key"
CONF_P2P_PASSWORD = "p2p_password"
CONF_UID = "uid"
CONF_PROTOCOL = "protocol"
CONF_AUDIO = "audio"
CONF_REGION = "region"
CONF_COUNTRY_CODE = "country_code"
DEFAULT_PROTOCOL = "3.3"
DEFAULT_AUDIO = True
REGIONS = {
    "eu": ("protect-eu.ismartlife.me", "a1.tuyaeu.com"),
    "us": ("protect-us.ismartlife.me", "a1.tuyaus.com"),
    "cn": ("protect.ismartlife.me", "a1.tuyacn.com"),
    "in": ("protect-in.ismartlife.me", "a1.tuyain.com"),
}
SIGNAL_UPDATED = DOMAIN + "_updated_{}"
