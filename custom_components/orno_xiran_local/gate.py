"""Forward the selected Gate 2 input to an explicitly configured HA entity."""

import asyncio
import logging
from time import monotonic

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Context, CoreState, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_GATE_CLOSED_SENSOR,
    CONF_GATE_ENABLED,
    CONF_GATE_INPUT,
    CONF_GATE_INPUT_INVERTED,
    CONF_GATE_SOURCE,
    CONF_GATE_TARGET,
    CONF_GATE_TOGGLE_WITHOUT_SENSOR,
    GATE_SOURCE_LAN,
    GATE_TARGET_ACTIONS,
)

_LOGGER = logging.getLogger(__name__)
_MIN_PRESS_INTERVAL = 2.0
_SWITCH_PRESS_INTERVAL = 10.0


@callback
def async_setup_gate_input(hass: HomeAssistant, entry: ConfigEntry) -> None:
    options = entry.options
    if not options.get(CONF_GATE_ENABLED, False):
        return

    target_ref = options.get(CONF_GATE_TARGET)
    if not target_ref:
        return

    registry = er.async_get(hass)
    closed_sensor_ref = options.get(CONF_GATE_CLOSED_SENSOR)
    toggle_without_sensor = options.get(CONF_GATE_TOGGLE_WITHOUT_SENSOR) is True
    next_press = float("-inf")
    opening: asyncio.Task[None] | None = None

    async def open_gate(domain: str, action: str, target: str, context: Context) -> None:
        try:
            await hass.services.async_call(domain, action, {ATTR_ENTITY_ID: target}, blocking=True, context=context)
        except HomeAssistantError as error:
            _LOGGER.warning("Could not run the external gate action for %s: %s", target, error)

    @callback
    def on_gate_request(context: Context | None = None) -> None:
        nonlocal next_press, opening
        if hass.state is not CoreState.running or entry.state is not ConfigEntryState.LOADED:
            return

        now = monotonic()
        if now < next_press or (opening is not None and not opening.done()):
            return

        target = er.async_resolve_entity_id(registry, target_ref)
        if (
            target is None
            or (target_state := hass.states.get(target)) is None
            or target_state.state == STATE_UNAVAILABLE
        ):
            return
        domain = target_state.domain
        if (action := GATE_TARGET_ACTIONS.get(domain)) is None:
            return

        interval = _MIN_PRESS_INTERVAL
        if domain == "switch":
            if target_state.state not in (STATE_ON, STATE_OFF):
                return
            if not toggle_without_sensor:
                if not closed_sensor_ref or (sensor := er.async_resolve_entity_id(registry, closed_sensor_ref)) is None:
                    return
                if not hass.states.is_state(sensor, STATE_OFF):
                    return
            interval = _SWITCH_PRESS_INTERVAL

        next_press = now + interval
        opening = entry.async_create_background_task(
            hass,
            open_gate(domain, action, target, context or Context()),
            "Open external gate",
        )

    if options.get(CONF_GATE_SOURCE) == GATE_SOURCE_LAN:
        entry.async_on_unload(async_dispatcher_connect(hass, entry.runtime_data.gate_2_signal, on_gate_request))
        return

    source_ref = options.get(CONF_GATE_INPUT)
    if not source_ref or (source := er.async_resolve_entity_id(registry, source_ref)) is None:
        return

    idle, pressed = (STATE_ON, STATE_OFF) if options.get(CONF_GATE_INPUT_INVERTED) else (STATE_OFF, STATE_ON)

    @callback
    def on_input_change(event: Event[EventStateChangedData]) -> None:
        old_state = event.data["old_state"]
        new_state = event.data["new_state"]
        if (
            old_state is not None
            and new_state is not None
            and old_state.state == idle
            and new_state.state == pressed
            and er.async_resolve_entity_id(registry, source_ref) == source
        ):
            on_gate_request(Context(parent_id=new_state.context.id, user_id=new_state.context.user_id))

    entry.async_on_unload(async_track_state_change_event(hass, source, on_input_change))
