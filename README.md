# GeekMagic Ultra SmallTV · ESPHome

ESPHome firmware for the ESP8266 GeekMagic Ultra with a 240×240 ST7789 display. Rotation order: **Current Weather → Two-Day Forecast → 24-Hour Clock**. Disabled screens are skipped; re-enabling Current Weather starts the rotation there. Each screen has an on/off switch and a 1–120 second duration in both the device web panel and Home Assistant. Defaults: all on, seven seconds each. Settings survive reboot; disabling all three blanks the display.

## Setup

1. Open `esphome-geekmagic-smalltv-esp8266mod.yml` in ESPHome Device Builder (tested with ESPHome 2026.11.1). Set the `weather_entity` substitution to a Home Assistant weather entity that provides daily forecasts. The top-left label uses that entity’s display name (`friendly_name`); give it a city name in Home Assistant if that is what you want displayed.
2. Add `wifi_ssid`, `wifi_password`, `setup_ap_password`, and `api_encryption_key` to Device Builder → **Secrets** (or an ignored `secrets.yaml` next to the device YAML). The setup AP password must be at least eight characters; generate a new API key for a new device with `openssl rand -base64 32`. Keep the existing API key when updating a paired device.
3. Install the firmware and pair it via the ESPHome integration. In that integration’s options for **this device**, enable **Allow the device to perform Home Assistant actions**. ESPHome uses the permission for `weather.get_forecasts`; the Home Assistant permission is not restricted to that action. Enable it only for trusted firmware. The device web panel is intended for a trusted LAN; do not expose it to the Internet.

The clock follows Home Assistant’s timezone. The daily forecast requires a reported condition, high and low from the weather provider; individual missing values appear as `--`.

## Evaluating additional screens

1. Inventory live HA entities and history for the room where the TV sits. Start with HVAC/temperature, purifier or air-quality readings, sun times, and now playing. Check update cadence and availability before selecting a source.
2. Shortlist screens that answer one question at a glance from across the room. Sketch each at 240×240 and decide what it should show when its source is unavailable or stale.
3. Add approved screens to the rotation with the same enable/duration controls. Validate layout on the physical display, source loss and recovery, and ESP8266 memory headroom before enabling a new screen by default.
