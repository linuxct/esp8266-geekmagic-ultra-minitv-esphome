"""Set up and reconfigure the GeekMagic Ultra SmallTV integration."""

import probatio

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.core import valid_entity_id
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
)

from . import (
    CONF_DEVICE_ACTION,
    CONF_STATION_CODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_DEVICE_ACTION,
    DOMAIN,
)
from .smalltv_miteco_ica import DEFAULT_STATION, STATION_CODE

_SETTINGS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_DEVICE_ACTION, default=DEFAULT_DEVICE_ACTION
        ): TextSelector(),
        probatio.Optional(CONF_WEATHER_ENTITY): EntitySelector(
            EntitySelectorConfig(filter={"domain": "weather"})
        ),
        probatio.Optional(CONF_STATION_CODE, default=DEFAULT_STATION): TextSelector(),
    }
)


class SmallTVConfigFlow(ConfigFlow, domain=DOMAIN):
    """Manage one configuration per ESPHome Set Data Card action."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Add a SmallTV by its ESPHome action."""
        return await self._async_step_settings("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Change the target action or outdoor feed for an existing entry."""
        return await self._async_step_settings(
            "reconfigure", user_input, self._get_reconfigure_entry()
        )

    async def _async_step_settings(
        self,
        step_id: str,
        user_input: dict[str, str] | None,
        entry: ConfigEntry | None = None,
    ) -> ConfigFlowResult:
        errors = {}
        suggested = entry.data if entry is not None else None
        if user_input is not None:
            suggested = user_input
            device_action = (
                user_input.get(CONF_DEVICE_ACTION, DEFAULT_DEVICE_ACTION).strip().lower()
            )
            weather_entity = user_input.get(CONF_WEATHER_ENTITY, "")
            station_code = user_input.get(CONF_STATION_CODE, "").strip() or DEFAULT_STATION

            if not (
                device_action.startswith("esphome.") and valid_entity_id(device_action)
            ):
                errors[CONF_DEVICE_ACTION] = "invalid_device_action"
            if weather_entity and not weather_entity.startswith("weather."):
                errors[CONF_WEATHER_ENTITY] = "invalid_weather_entity"
            if not STATION_CODE.fullmatch(station_code):
                errors[CONF_STATION_CODE] = "invalid_station_code"

            if not errors:
                existing_entry = await self.async_set_unique_id(device_action)
                if existing_entry is not None and existing_entry is not entry:
                    return self.async_abort(reason="already_configured")

                data = {
                    CONF_DEVICE_ACTION: device_action,
                    CONF_WEATHER_ENTITY: weather_entity,
                    CONF_STATION_CODE: station_code,
                }
                if entry is not None:
                    return self.async_update_and_abort(
                        entry,
                        unique_id=device_action,
                        title=device_action,
                        data_updates=data,
                    )
                return self.async_create_entry(title=device_action, data=data)

        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(_SETTINGS_SCHEMA, suggested),
            errors=errors,
        )
