"""Feed the SmallTV's outdoor weather-group card from MITECO and HA weather."""

import asyncio
from datetime import datetime, timedelta
from http import HTTPStatus
import logging
from math import isfinite
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from . import (
    CONF_DEVICE_ACTION,
    CONF_STATION_CODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_DEVICE_ACTION,
)
from .smalltv_miteco_ica import (
    DEFAULT_STATION,
    FEED,
    MAX_BYTES,
    TIMEOUT,
    USER_AGENT,
    parse_feed,
)

_LOGGER = logging.getLogger(__name__)
_POLL_SECONDS = 600
_PUSH_SECONDS = 60
_WEATHER_MAX_AGE = timedelta(hours=2)
_NO_DATA = "Sin datos"


async def _async_poll(
    hass: HomeAssistant, session: ClientSession, station_code: str
) -> dict[str, object] | None:
    try:
        async with session.get(
            FEED,
            allow_redirects=False,
            headers={"User-Agent": USER_AGENT},
            timeout=ClientTimeout(total=TIMEOUT),
        ) as response:
            if response.status != HTTPStatus.OK:
                _LOGGER.debug("MITECO feed returned HTTP %s", response.status)
                return None
            body = bytearray()
            async for chunk in response.content.iter_chunked(32 * 1024):
                if len(body) + len(chunk) > MAX_BYTES:
                    _LOGGER.debug("MITECO feed exceeds the size limit")
                    return None
                body.extend(chunk)
    except (ClientError, TimeoutError) as err:
        _LOGGER.debug("Could not fetch the MITECO feed: %s", err)
        return None

    reading = await hass.async_add_executor_job(
        parse_feed, body, station_code, dt_util.utcnow()
    )
    if reading["status"] == "ok":
        return reading
    _LOGGER.debug("MITECO station %s: %s", station_code, reading["status"])
    return None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _weather_values(state: State | None, now: datetime) -> tuple[str, str]:
    if (
        state is None
        or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        or not timedelta(0) <= now - state.last_reported < _WEATHER_MAX_AGE
    ):
        return _NO_DATA, _NO_DATA

    attrs = state.attributes
    wind = pressure = _NO_DATA
    speed = _number(attrs.get("wind_speed"))
    unit = attrs.get("wind_speed_unit")
    if speed is not None and speed >= 0 and unit:
        wind = f"{round(speed, 0 if speed >= 10 else 1):g} {unit}"
    pressure_value = _number(attrs.get("pressure"))
    unit = attrs.get("pressure_unit")
    if pressure_value is not None and pressure_value > 0 and unit:
        digits = 0 if unit in ("hPa", "mbar", "mmHg", "Pa") else (
            2 if pressure_value < 5 else 1
        )
        pressure = f"{round(pressure_value, digits):g} {unit}"
    return wind, pressure


async def _async_push(
    hass: HomeAssistant,
    domain: str,
    service: str,
    weather_entity: str,
    reading: dict[str, object] | None,
) -> None:
    if not hass.services.has_service(domain, service):
        return

    now = dt_util.utcnow()
    subtitle, ica_label, ica_value = "MITECO", "ICA", _NO_DATA
    if (
        reading is not None
        and datetime.fromisoformat(str(reading["observed_at"]))
        <= now
        < datetime.fromisoformat(str(reading["valid_until"]))
    ):
        subtitle = str(reading["station_name"]).title()
        if reading["partial"]:
            ica_label = "ICA*"
        ica_value = f"{reading['category']}/6 {reading['pollutant']}"

    wind, pressure = _weather_values(hass.states.get(weather_entity), now)
    try:
        await hass.services.async_call(
            domain,
            service,
            {
                "slot": 0,
                "weather_group": True,
                "title": "Aire exterior",
                "subtitle": subtitle,
                "label_1": ica_label,
                "value_1": ica_value,
                "label_2": "Viento",
                "value_2": wind,
                "label_3": "Presión",
                "value_3": pressure,
            },
            blocking=True,
        )
    except HomeAssistantError as err:
        # The service may disappear or its ESPHome device may disconnect mid-call.
        _LOGGER.debug(
            "Could not send the SmallTV outdoor card to %s.%s: %s", domain, service, err
        )


async def async_start_outdoor(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Start optional polling and card updates for one configured device."""
    if not (weather_entity := entry.data.get(CONF_WEATHER_ENTITY)):
        return

    action = entry.data.get(CONF_DEVICE_ACTION, DEFAULT_DEVICE_ACTION)
    domain, service = action.split(".", 1)
    station_code = entry.data.get(CONF_STATION_CODE, DEFAULT_STATION)
    session = async_get_clientsession(hass)
    reading = None
    refreshed = asyncio.Event()

    async def async_poll_loop() -> None:
        nonlocal reading
        while True:
            reading = await _async_poll(hass, session, station_code)
            refreshed.set()
            await asyncio.sleep(_POLL_SECONDS)

    async def async_push_loop() -> None:
        while True:
            refreshed.clear()
            await _async_push(hass, domain, service, weather_entity, reading)
            try:
                async with asyncio.timeout(_PUSH_SECONDS):
                    await refreshed.wait()
            except TimeoutError:
                pass

    entry.async_create_background_task(hass, async_poll_loop(), "SmallTV MITECO poll")
    entry.async_create_background_task(hass, async_push_loop(), "SmallTV outdoor card")
