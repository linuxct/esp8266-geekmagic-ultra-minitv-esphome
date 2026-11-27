# GeekMagic Ultra SmallTV · ESPHome

ESPHome firmware for the ESP8266 GeekMagic Ultra with a 240×240 ST7789 display. Rotation: **24-Hour Clock → Current Weather → Two-Day Forecast → Outdoor Air → custom weather cards → general data cards**. Disabled screens are skipped; general data cards run in slot order. Re-enabling Current Weather restarts at the first enabled screen. Each screen has an on/off switch and a 1–120 second duration in the web panel and Home Assistant. Defaults: the original three screens on, optional screens off, seven seconds each. Settings survive reboot.

> **LLM agent–driven project.** For best results, give your agent this repo and ask it to follow [`AGENTS.md`](AGENTS.md) to install the firmware and configure Home Assistant for you.

## Firmware installation via ESPHome

HACS installs the Home Assistant companion; it does not build or flash the ESP8266. Install the firmware once with ESPHome Device Builder, then change data sources in Home Assistant without reflashing.

1. Put `esphome-geekmagic-smalltv-esp8266mod.yml` and `smalltv_data_cards.h` in the same ESPHome config directory (tested with ESPHome 2026.11.1). Set `weather_entity` to a Home Assistant weather entity that provides daily forecasts. The top-left label uses that entity’s display name (`friendly_name`); give it a city name in Home Assistant if that is what you want displayed.
2. Add `wifi_ssid`, `wifi_password`, `setup_ap_password`, and `api_encryption_key` to Device Builder → **Secrets** (or an ignored `secrets.yaml` next to the device YAML). The setup AP password must be at least eight characters; generate a new API key for a new device with `openssl rand -base64 32`. Keep the existing API key when updating a paired device.
3. Install the firmware and pair it via the ESPHome integration. In that integration’s options for **this device**, enable **Allow the device to perform Home Assistant actions**. ESPHome uses the permission for `weather.get_forecasts`; the Home Assistant permission is not restricted to that action. Enable it only for trusted firmware. The device web panel is intended for a trusted LAN; do not expose it to the Internet.

The clock follows Home Assistant’s timezone. The daily forecast requires a reported condition, high and low from the weather provider; individual missing values appear as `--`.

## Home Assistant companion via HACS

This path is available once the integration files are published in the public GitHub repository. In HACS, add `linuxct/esp8266-geekmagic-ultra-minitv-esphome` as a custom repository with the **Integration** category, download **GeekMagic SmallTV**, and restart Home Assistant. Then use **Settings → Devices & services → Add integration → GeekMagic SmallTV**. Set the ESPHome action for your node, optionally select a weather entity for the outdoor card, and enter a station code. To change these choices, reconfigure the integration.

The companion installs the data-card blueprint if it is missing. It does not overwrite an existing copy. To update that copy, merge or replace it with the bundled version and reload automations.

If you already installed the manual outdoor package, remove that package and restart Home Assistant before enabling outdoor air in the integration. Otherwise both configurations send to slot 0. Existing blueprint-based automations do not need to be recreated.

## Home Assistant data cards

1. If you are not using the companion, copy the bundled [`entity_card.yaml`](custom_components/smalltv/blueprints/entity_card.yaml) to `/config/blueprints/automation/smalltv/`. Reload automations if needed, then open **Settings → Automations & scenes → Blueprints → SmallTV entity card → Create automation**.
2. Pick slot 1, 2, or 3 (one automation per slot) and a short title. For each row, select an entity and enter a label. An optional attribute key displays that attribute instead of the state; numeric units and decimal places can be overridden. Edit these choices in Home Assistant without rebuilding firmware. Lists and maps show counts; unavailable values show `--`. Long text is shortened, and the LCD font supports Latin text and common sensor unit symbols.
3. Enable the matching **Data Card** screen on the device or in Home Assistant. Screen content is refreshed on source changes and every minute; a card is skipped if Home Assistant has stopped sending it for five minutes. Cards selecting a `weather.*` source are grouped automatically; choose **Group with weather screens** for weather readings coming from other domains.

[`entity_cards.yaml`](home-assistant/examples/entity_cards.yaml) has examples for office temperature, humidity and CO₂; Midea mode, setpoint and room temperature; and Xiaomi purifier power, PM2.5 and device-reported AQI. Replace the entity IDs on other installations. The purifier's own AQI is not the official outdoor index.

## Murcia outdoor air

1. With the companion, select a weather entity and station in the integration's setup or reconfigure form. For a manual setup instead, copy [`smalltv_outdoor_air.yaml`](home-assistant/packages/smalltv_outdoor_air.yaml) into a Home Assistant [packages directory](https://www.home-assistant.io/docs/configuration/packages/) and [`smalltv_miteco_ica.py`](custom_components/smalltv/smalltv_miteco_ica.py) into `/config/scripts/`. Check the configuration and restart Home Assistant. The manual setup uses the **SmallTV MITECO station code** helper and `weather_entity` in the package.
2. Enable **Outdoor Air Screen**. San Basilio (`30030007`) is the default; use `30030015` for Ronda Sur, or another national station code from the feed. The card combines the feed with wind and pressure from the chosen weather entity. Only Home Assistant needs outbound HTTPS access to `ica.miteco.es`.
3. The outdoor card shows Spain's **ICA category (1–6)** and the dominant pollutant, not US AQI. `ICA*` means partial pollutant coverage. Invalid, missing, and expired readings are shown as `Sin datos`. Source: [MITECO's published hourly feed](https://datos.gob.es/es/catalogo/e05068001-indice-nacional-de-calidad-del-aire), provisional data, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [SINQLAIR](https://sinqlair.carm.es/calidadaire/) is Murcia's regional dashboard; it is not the feed used by the poller.

Next candidates to configure through the blueprint: sunrise/sunset and now playing. Check update cadence and the unavailable state before adding either to the rotation.
