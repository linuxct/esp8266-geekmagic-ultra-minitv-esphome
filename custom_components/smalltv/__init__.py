"""Home Assistant integration for the GeekMagic Ultra SmallTV."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

DOMAIN = "smalltv"
CONF_DEVICE_ACTION = "device_action"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_STATION_CODE = "station_code"
DEFAULT_DEVICE_ACTION = "esphome.geek_magic_ultra_set_data_card"
_BLUEPRINT_NAME = "entity_card.yaml"


def _install_blueprint(destination: Path) -> bool:
    """Install the bundled file without replacing an existing blueprint."""
    if destination.exists():
        return False

    source = Path(__file__).parent / "blueprints" / _BLUEPRINT_NAME
    contents = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("xb") as blueprint:
            blueprint.write(contents)
    except FileExistsError:
        return False
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changes to the config entry data."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Make the entity-card blueprint available and start the optional feed."""
    # Keep this module importable by the standalone MITECO polling script.
    from homeassistant.components.automation.helpers import async_get_blueprints
    from homeassistant.exceptions import ConfigEntryError

    from .outdoor import async_start_outdoor

    blueprints = async_get_blueprints(hass)
    destination = blueprints.blueprint_folder / DOMAIN / _BLUEPRINT_NAME
    try:
        installed = await hass.async_add_executor_job(_install_blueprint, destination)
    except OSError as err:
        raise ConfigEntryError(
            f"Could not install the SmallTV entity-card blueprint: {err}"
        ) from err
    if installed:
        await blueprints.async_reset_cache()

    await async_start_outdoor(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entry-owned callbacks; leave the installed blueprint in place."""
    return True
