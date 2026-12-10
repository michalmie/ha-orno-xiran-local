"""UI-only setup, one-time Tuya provisioning or fully manual device credentials."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import CONF_EMAIL, CONF_HOST, CONF_NAME, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .cloud import ProvisioningError, async_get_credentials, async_login_and_list
from .const import (
    CONF_AUDIO,
    CONF_COUNTRY_CODE,
    CONF_DEVICE_ID,
    CONF_GATE_CLOSED_SENSOR,
    CONF_GATE_ENABLED,
    CONF_GATE_INPUT,
    CONF_GATE_INPUT_INVERTED,
    CONF_GATE_SOURCE,
    CONF_GATE_TARGET,
    CONF_GATE_TOGGLE_WITHOUT_SENSOR,
    CONF_LOCAL_KEY,
    CONF_LOCAL_UNLOCK,
    CONF_P2P_PASSWORD,
    CONF_PROTOCOL,
    CONF_RECORD_DURATION,
    CONF_RECORD_ON_RING,
    CONF_REGION,
    CONF_UID,
    DEFAULT_AUDIO,
    DEFAULT_PROTOCOL,
    DEFAULT_RECORD_DURATION,
    DOMAIN,
    GATE_SOURCE_CONTACT,
    GATE_SOURCE_LAN,
    GATE_TARGET_ACTIONS,
    REGIONS,
)
from .discovery import async_discover_host
from .runtime import BridgeError, async_validate_credentials

_PASSWORD = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))


def _network_schema(defaults: dict, *, credentials: bool = False, editing: bool = False) -> vol.Schema:
    fields = {
        vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "ORNO XIRAN")): str,
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
        vol.Required(CONF_AUDIO, default=defaults.get(CONF_AUDIO, DEFAULT_AUDIO)): bool,
    }
    if credentials:
        required = vol.Optional if editing else vol.Required
        fields.update(
            {
                vol.Required(CONF_DEVICE_ID, default=defaults.get(CONF_DEVICE_ID, "")): str,
                required(CONF_LOCAL_KEY): _PASSWORD,
                required(CONF_P2P_PASSWORD): _PASSWORD,
                required(CONF_UID): str,
                vol.Required(CONF_PROTOCOL, default=defaults.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)): vol.In(
                    ["3.3", "3.4", "3.5"]
                ),
            }
        )
    return vol.Schema(fields)


class XiranConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        self._account = None
        self._candidates = []
        self._prepared: dict = {}

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=["account", "manual"])

    async def async_step_account(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self._account, self._candidates = await async_login_and_list(
                    user_input[CONF_EMAIL],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_COUNTRY_CODE],
                    user_input[CONF_REGION],
                )
                # Neither email nor account password is kept on the flow or entry.
                return await self.async_step_device()
            except ProvisioningError as error:
                errors["base"] = error.reason
        return self.async_show_form(
            step_id="account",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL)
                    ),
                    vol.Required(CONF_PASSWORD): _PASSWORD,
                    vol.Required(CONF_COUNTRY_CODE, default="48"): str,
                    vol.Required(CONF_REGION, default="eu"): vol.In(list(REGIONS)),
                }
            ),
            errors=errors,
        )

    async def async_step_device(self, user_input=None):
        errors = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip()
            await self.async_set_unique_id(device_id)
            self._abort_if_unique_id_configured()
            try:
                self._prepared = await async_get_credentials(self._account, device_id)
                self._account = None
                self._prepared[CONF_PROTOCOL] = DEFAULT_PROTOCOL
                self._prepared[CONF_NAME] = next(
                    (d.name for d in self._candidates if d.device_id == device_id), "ORNO XIRAN"
                )
                host = await async_discover_host(device_id)
                if host:
                    self._prepared[CONF_HOST] = host
                return await self.async_step_network()
            except ProvisioningError as error:
                errors["base"] = error.reason
        choices = [selector.SelectOptionDict(value=d.device_id, label=d.name) for d in self._candidates]
        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=choices,
                            custom_value=True,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_network(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {**self._prepared, **user_input}
            try:
                data = await async_validate_credentials(self.hass, data)
                return self.async_create_entry(title=data[CONF_NAME], data=data)
            except BridgeError as error:
                errors["base"] = error.reason
        return self.async_show_form(step_id="network", data_schema=_network_schema(self._prepared), errors=errors)

    async def async_step_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID].strip()
            await self.async_set_unique_id(device_id)
            self._abort_if_unique_id_configured()
            data = {**user_input, CONF_DEVICE_ID: device_id}
            try:
                data = await async_validate_credentials(self.hass, data)
                return self.async_create_entry(title=data[CONF_NAME], data=data)
            except BridgeError as error:
                errors["base"] = error.reason
        return self.async_show_form(step_id="manual", data_schema=_network_schema({}, credentials=True), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            data = dict(entry.data)
            for key, value in user_input.items():
                if value != "":
                    data[key] = value
            if data[CONF_DEVICE_ID] != entry.data[CONF_DEVICE_ID]:
                errors["base"] = "wrong_device"
            else:
                try:
                    data = await async_validate_credentials(self.hass, data)
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                except BridgeError as error:
                    errors["base"] = error.reason
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_network_schema(dict(entry.data), credentials=True, editing=True),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return XiranOptionsFlow()


class XiranOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        options = self.config_entry.options
        if user_input is not None:
            self._options = {**options, **user_input}
            enabled = self._options.get(CONF_GATE_ENABLED, False)
            if not enabled or self._options.get(CONF_GATE_SOURCE) == GATE_SOURCE_LAN:
                self._options.pop(CONF_GATE_INPUT, None)
                self._options.pop(CONF_GATE_INPUT_INVERTED, None)
            if enabled:
                return await self.async_step_external_gate()
            self._options.pop(CONF_GATE_CLOSED_SENSOR, None)
            self._options.pop(CONF_GATE_TARGET, None)
            self._options.pop(CONF_GATE_TOGGLE_WITHOUT_SENSOR, None)
            return self.async_create_entry(data=self._options)
        default_source = GATE_SOURCE_CONTACT if options.get(CONF_GATE_INPUT) else GATE_SOURCE_LAN
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_AUDIO,
                        default=options.get(CONF_AUDIO, self.config_entry.data.get(CONF_AUDIO, DEFAULT_AUDIO)),
                    ): bool,
                    vol.Required(CONF_LOCAL_UNLOCK, default=options.get(CONF_LOCAL_UNLOCK, False)): bool,
                    vol.Required(CONF_RECORD_ON_RING, default=options.get(CONF_RECORD_ON_RING, False)): bool,
                    vol.Required(
                        CONF_RECORD_DURATION, default=options.get(CONF_RECORD_DURATION, DEFAULT_RECORD_DURATION)
                    ): vol.All(vol.Coerce(int), vol.Range(min=1)),
                    vol.Required(CONF_GATE_ENABLED, default=options.get(CONF_GATE_ENABLED, False)): bool,
                    vol.Required(
                        CONF_GATE_SOURCE, default=options.get(CONF_GATE_SOURCE, default_source)
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[GATE_SOURCE_LAN, GATE_SOURCE_CONTACT], translation_key=CONF_GATE_SOURCE
                        )
                    ),
                }
            ),
        )

    async def async_step_external_gate(self, user_input=None):
        registry = er.async_get(self.hass)
        errors = {}
        contact = self._options.get(CONF_GATE_SOURCE) == GATE_SOURCE_CONTACT
        entities = {CONF_GATE_TARGET: list(GATE_TARGET_ACTIONS)}
        if contact:
            entities[CONF_GATE_INPUT] = ["binary_sensor"]
        if user_input is not None:
            saved = dict(user_input)
            for key, domains in entities.items():
                reference = self._gate_entity_reference(registry, user_input[key], domains)
                if reference is None:
                    errors[key] = "invalid_gate_entity"
                else:
                    saved[key] = reference
            if not errors:
                toggle_without_sensor = saved.pop(CONF_GATE_TOGGLE_WITHOUT_SENSOR, False)
                if saved[CONF_GATE_TARGET] != self._options.get(CONF_GATE_TARGET):
                    self._options.pop(CONF_GATE_CLOSED_SENSOR, None)
                self._options.update(saved)
                target = er.async_resolve_entity_id(registry, saved[CONF_GATE_TARGET])
                is_switch = target is not None and target.startswith("switch.")
                self._options.pop(CONF_GATE_TOGGLE_WITHOUT_SENSOR, None)
                if is_switch and toggle_without_sensor:
                    self._options[CONF_GATE_TOGGLE_WITHOUT_SENSOR] = True
                if is_switch and not toggle_without_sensor:
                    if (sensor := self._paired_gate_sensor(registry)) is None:
                        return await self.async_step_gate_position()
                    self._options[CONF_GATE_CLOSED_SENSOR] = sensor
                else:
                    self._options.pop(CONF_GATE_CLOSED_SENSOR, None)
                return self.async_create_entry(data=self._options)

        current = self._options if user_input is None else user_input
        fields = {
            vol.Required(key): selector.EntitySelector(selector.EntitySelectorConfig(domain=domains))
            for key, domains in entities.items()
        }
        toggle_field = vol.Required(
            CONF_GATE_TOGGLE_WITHOUT_SENSOR, default=current.get(CONF_GATE_TOGGLE_WITHOUT_SENSOR, False)
        )
        fields[toggle_field] = bool
        if contact:
            fields[vol.Required(CONF_GATE_INPUT_INVERTED, default=current.get(CONF_GATE_INPUT_INVERTED, False))] = bool
        defaults = {
            key: entity_id
            for key in entities
            if (reference := current.get(key)) and (entity_id := er.async_resolve_entity_id(registry, reference))
        }
        return self.async_show_form(
            step_id="external_gate",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), defaults),
            errors=errors,
        )

    def _gate_entity_reference(self, registry: er.EntityRegistry, reference: str, domains: list[str]) -> str | None:
        registered = registry.async_get(reference)
        if registered is not None:
            return registered.id if not registered.disabled and registered.domain in domains else None
        state = self.hass.states.get(reference)
        return reference if state is not None and state.domain in domains else None

    def _paired_gate_sensor(self, registry: er.EntityRegistry) -> str | None:
        target = registry.async_get(self._options[CONF_GATE_TARGET])
        if target is None or target.device_id is None:
            return None
        source = self._options.get(CONF_GATE_INPUT)
        candidates = [
            entity.id
            for entity in er.async_entries_for_device(registry, target.device_id)
            if entity.domain == "binary_sensor"
            and (entity.device_class or entity.original_device_class) == BinarySensorDeviceClass.GARAGE_DOOR
            and entity.id != source
        ]
        return candidates[0] if len(candidates) == 1 else None

    async def async_step_gate_position(self, user_input=None):
        registry = er.async_get(self.hass)
        errors = {}
        if user_input is not None:
            reference = self._gate_entity_reference(registry, user_input[CONF_GATE_CLOSED_SENSOR], ["binary_sensor"])
            if reference is None or reference == self._options.get(CONF_GATE_INPUT):
                errors[CONF_GATE_CLOSED_SENSOR] = "invalid_gate_position_sensor"
            else:
                return self.async_create_entry(data={**self._options, CONF_GATE_CLOSED_SENSOR: reference})

        saved = self._options.get(CONF_GATE_CLOSED_SENSOR)
        defaults = {}
        if user_input is not None:
            defaults = user_input
        elif saved and (entity_id := er.async_resolve_entity_id(registry, saved)):
            defaults[CONF_GATE_CLOSED_SENSOR] = entity_id
        schema = vol.Schema(
            {
                vol.Required(CONF_GATE_CLOSED_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="binary_sensor")
                )
            }
        )
        return self.async_show_form(
            step_id="gate_position", data_schema=self.add_suggested_values_to_schema(schema, defaults), errors=errors
        )
