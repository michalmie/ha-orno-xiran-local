"""Forward a physical gate contact to an explicitly configured HA entity."""

import asyncio
import logging
from time import monotonic

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Context, CoreState, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONF_GATE_ENABLED, CONF_GATE_INPUT, CONF_GATE_INPUT_INVERTED, CONF_GATE_TARGET, GATE_TARGET_ACTIONS

_LOGGER = logging.getLogger(__name__)
_MIN_PRESS_INTERVAL = 2.0


@callback
def async_setup_gate_input(hass: HomeAssistant, entry: ConfigEntry) -> None:
    options = entry.options
    if not options.get(CONF_GATE_ENABLED, False):
        return

    source_ref = options.get(CONF_GATE_INPUT)
    target_ref = options.get(CONF_GATE_TARGET)
    if not source_ref or not target_ref:
        return

    registry = er.async_get(hass)
    if (source := er.async_resolve_entity_id(registry, source_ref)) is None:
        return

    idle, pressed = (STATE_ON, STATE_OFF) if options.get(CONF_GATE_INPUT_INVERTED) else (STATE_OFF, STATE_ON)
    last_press = float("-inf")
    opening: asyncio.Task[None] | None = None

    async def open_gate(domain: str, action: str, target: str, context: Context) -> None:
        try:
            await hass.services.async_call(domain, action, {ATTR_ENTITY_ID: target}, blocking=True, context=context)
        except HomeAssistantError as error:
            _LOGGER.warning("Could not run the external gate action for %s: %s", target, error)

    @callback
    def on_input_change(event: Event[EventStateChangedData]) -> None:
        nonlocal last_press, opening
        old_state = event.data["old_state"]
        new_state = event.data["new_state"]
        if (
            hass.state is not CoreState.running
            or entry.state is not ConfigEntryState.LOADED
            or old_state is None
            or new_state is None
            or old_state.state != idle
            or new_state.state != pressed
            or er.async_resolve_entity_id(registry, source_ref) != source
        ):
            return

        now = monotonic()
        if now - last_press < _MIN_PRESS_INTERVAL or (opening is not None and not opening.done()):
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

        last_press = now
        context = Context(parent_id=new_state.context.id, user_id=new_state.context.user_id)
        opening = entry.async_create_background_task(
            hass,
            open_gate(domain, action, target, context),
            "Open external gate",
        )

    entry.async_on_unload(async_track_state_change_event(hass, source, on_input_change))
