"""Exercise HA's flow manager, including secret retention and reconfiguration."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.orno_xiran_local.cloud import CameraCandidate, ProvisioningError, ProvisioningSession
from custom_components.orno_xiran_local.const import DOMAIN
from custom_components.orno_xiran_local.runtime import BridgeError

FLOW = "custom_components.orno_xiran_local.config_flow"


async def test_manual_setup_never_calls_cloud(hass, credentials):
    with (
        patch(FLOW + ".async_validate_credentials", AsyncMock(return_value=credentials)) as validate,
        patch(FLOW + ".async_login_and_list", AsyncMock()) as login,
        patch("custom_components.orno_xiran_local.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert result["type"] is FlowResultType.MENU
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
        assert result["step_id"] == "manual"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], credentials)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"] == credentials
        validate.assert_awaited_once()
        login.assert_not_awaited()


async def test_account_setup_discards_account_secrets(hass, credentials):
    account = ProvisioningSession("test_account_uid", "fake_transient_sid", "eu")
    selected = {key: credentials[key] for key in ("device_id", "local_key", "p2p_password", "uid")}
    with (
        patch(
            FLOW + ".async_login_and_list",
            AsyncMock(return_value=(account, [CameraCandidate(credentials["device_id"], credentials["name"])])),
        ),
        patch(FLOW + ".async_get_credentials", AsyncMock(return_value=selected)),
        patch(FLOW + ".async_discover_host", AsyncMock(return_value=credentials["host"])),
        patch(FLOW + ".async_validate_credentials", AsyncMock(return_value=credentials)),
        patch("custom_components.orno_xiran_local.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "account"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "email": "person@example.invalid",
                "password": "fake_account_password",
                "country_code": "48",
                "region": "eu",
            },
        )
        assert result["step_id"] == "device"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_id": credentials["device_id"]}
        )
        assert result["step_id"] == "network"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "name": credentials["name"],
                "host": credentials["host"],
                "audio": True,
            },
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        data = repr(result["data"])
        for secret in ("person@example.invalid", "fake_account_password", "fake_transient_sid"):
            assert secret not in data
        assert result["data"]["p2p_password"] == "fakeP2Ppw"


async def test_auth_failure_is_sanitized(hass):
    with patch(FLOW + ".async_login_and_list", AsyncMock(side_effect=ProvisioningError("invalid_auth"))):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "account"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "email": "person@example.invalid",
                "password": "fake_account_password",
                "country_code": "48",
                "region": "eu",
            },
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "invalid_auth"}
        assert "fake_account_password" not in repr(result)


async def test_duplicate_is_rejected_before_network_validation(hass, credentials):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=credentials["device_id"], data=credentials)
    entry.add_to_hass(hass)
    with patch(FLOW + ".async_validate_credentials", AsyncMock()) as validate:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], credentials)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"
        validate.assert_not_awaited()


async def test_no_video_does_not_create_entry(hass, credentials):
    with patch(FLOW + ".async_validate_credentials", AsyncMock(side_effect=BridgeError("no_video"))):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], credentials)
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "no_video"}
        assert not hass.config_entries.async_entries(DOMAIN)


async def test_reconfigure_keeps_blank_keys(hass, credentials):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=credentials["device_id"], data=credentials)
    entry.add_to_hass(hass)
    with (
        patch(FLOW + ".async_validate_credentials", AsyncMock(side_effect=lambda _, data: data)),
        patch.object(hass.config_entries, "async_reload", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "name": "Moved monitor",
                "host": "192.168.8.21",
                "device_id": credentials["device_id"],
                "protocol": "3.3",
                "audio": False,
                "local_key": "",
                "p2p_password": "",
                "uid": "",
            },
        )
        assert result["type"] is FlowResultType.ABORT
        assert entry.data["host"] == "192.168.8.21"
        assert entry.data["local_key"] == credentials["local_key"]
        assert entry.data["p2p_password"] == credentials["p2p_password"]


async def test_external_gate_options_validate_store_and_disable(hass, credentials):
    entry = MockConfigEntry(domain=DOMAIN, data=credentials, options={"local_unlock": True})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    sensor = registry.async_get_or_create("binary_sensor", "test", "contact", suggested_object_id="monitor_contact")
    gate = registry.async_get_or_create("cover", "test", "gate", suggested_object_id="driveway")
    options = {
        "audio": False,
        "local_unlock": True,
        "gate_enabled": True,
        "gate_source": "contact",
        "record_on_ring": True,
        "record_duration": 45,
    }

    result = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = result["data_schema"]({})
    assert defaults["record_on_ring"] is False
    assert defaults["record_duration"] == 30
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["step_id"] == "external_gate"

    selection = {"gate_input": sensor.entity_id, "gate_target": "cover.missing", "gate_input_inverted": True}
    result = await hass.config_entries.options.async_configure(result["flow_id"], selection)
    assert result["errors"] == {"gate_target": "invalid_gate_entity"}
    assert entry.options == {"local_unlock": True}

    selection["gate_target"] = gate.entity_id
    result = await hass.config_entries.options.async_configure(result["flow_id"], selection)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {**options, "gate_input": sensor.id, "gate_target": gate.id, "gate_input_inverted": True}

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["step_id"] == "external_gate"
    fields = {str(field): field for field in result["data_schema"].schema}
    assert fields["gate_input"].description["suggested_value"] == sensor.entity_id
    assert fields["gate_target"].description["suggested_value"] == gate.entity_id
    assert fields["gate_input_inverted"].default() is True

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**options, "gate_enabled": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {**options, "gate_enabled": False}


async def test_switch_legacy_contact_to_lan_without_reselecting_target(hass, credentials):
    registry = er.async_get(hass)
    target = registry.async_get_or_create("cover", "test", "gate", suggested_object_id="driveway")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={
            "gate_enabled": True,
            "gate_input": "binary_sensor.monitor_contact",
            "gate_input_inverted": True,
            "gate_target": target.id,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["data_schema"]({})["gate_source"] == "contact"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"gate_source": "lan"})
    assert result["step_id"] == "external_gate"
    fields = {str(field): field for field in result["data_schema"].schema}
    assert fields.keys() == {"gate_target", "gate_toggle_without_sensor"}
    assert fields["gate_target"].description["suggested_value"] == target.entity_id

    result = await hass.config_entries.options.async_configure(result["flow_id"], {"gate_target": target.entity_id})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["gate_source"] == "lan"
    assert entry.options["gate_target"] == target.id
    assert "gate_input" not in entry.options
    assert "gate_input_inverted" not in entry.options


@pytest.mark.parametrize("contact_count", [0, 1, 2])
async def test_gate_switch_finds_a_unique_position_sensor_or_asks(hass, credentials, contact_count):
    entry = MockConfigEntry(domain=DOMAIN, data=credentials)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, "driveway")})
    registry = er.async_get(hass)
    relay = registry.async_get_or_create(
        "switch", "mqtt", "driveway", device_id=device.id, hidden_by=er.RegistryEntryHider.INTEGRATION
    )
    contacts = [
        registry.async_get_or_create(
            "binary_sensor",
            "mqtt",
            f"driveway_contact_{index}",
            device_id=device.id,
            original_device_class="garage_door",
        )
        for index in range(contact_count)
    ]
    registry.async_get_or_create("binary_sensor", "mqtt", "relay_online", device_id=device.id)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"gate_enabled": True})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"gate_target": relay.entity_id})
    if contact_count == 1:
        sensor_ref = contacts[0].id
    else:
        assert result["step_id"] == "gate_position"
        assert not entry.options
        sensor_ref = "binary_sensor.separate_gate_sensor"
        hass.states.async_set(sensor_ref, "off")
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"gate_closed_sensor": sensor_ref}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["gate_target"] == relay.id
    assert entry.options["gate_closed_sensor"] == sensor_ref
    assert entry.options["gate_source"] == "lan"


async def test_gate_switch_can_skip_position_only_when_explicitly_selected(hass, credentials):
    target = "switch.driveway"
    sensor = "binary_sensor.driveway_contact"
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=credentials,
        options={"gate_enabled": True, "gate_source": "lan", "gate_target": target, "gate_closed_sensor": sensor},
    )
    entry.add_to_hass(hass)
    hass.states.async_set(target, "on")
    hass.states.async_set(sensor, "unavailable")

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    fields = {str(field): field for field in result["data_schema"].schema}
    assert fields["gate_toggle_without_sensor"].default() is False
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"gate_target": target, "gate_toggle_without_sensor": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["gate_toggle_without_sensor"] is True
    assert "gate_closed_sensor" not in entry.options

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    fields = {str(field): field for field in result["data_schema"].schema}
    assert fields["gate_toggle_without_sensor"].default() is True
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"gate_target": target, "gate_toggle_without_sensor": False}
    )
    assert result["step_id"] == "gate_position"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"gate_closed_sensor": sensor})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "gate_toggle_without_sensor" not in entry.options
    assert entry.options["gate_closed_sensor"] == sensor
