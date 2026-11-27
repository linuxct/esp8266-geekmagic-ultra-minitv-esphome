"""Read MITECO's provisional national ICA, not US AQI, as one JSON object.

Source: Ministerio para la Transición Ecológica y el Reto Demográfico (CC BY 4.0).
Schema: https://ica.miteco.es/datos/DICCIONARIO_DE_DATOS.txt
"""

from __future__ import annotations

import csv
import http.client
import io
import json
import re
import sys
from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from urllib.parse import urlsplit


FEED = "https://ica.miteco.es/datos/ica-ultima-hora.csv"
DEFAULT_STATION = "30030007"  # San Basilio, Murcia
STATION_CODE = re.compile(r"[1-9][0-9]{0,7}")
FIELDS = {"cod_estacion", "nombre", "activa", "fecha", "indice", "debido_a"}
POLLUTANTS = {"PM10", "PM2.5", "O3", "NO2", "SO2"}
INDEX_CODES = {
    str(category * factor): (category, factor == 10)
    for category in range(1, 7)
    for factor in (1, 10)
}
MAX_AGE = timedelta(hours=2)
MAX_BYTES = 512 * 1024
TIMEOUT = 8  # Seconds per network operation; HA also caps the command runtime.
USER_AGENT = "SmallTV-ICA/1.0"


def parse_reading(
    lines: Iterable[str], station_code: str, now: datetime
) -> dict[str, object]:
    """Select the latest hour for one station without falling back to old data."""
    reader = csv.DictReader(lines, strict=True)
    columns = reader.fieldnames or []
    if not FIELDS.issubset(columns) or len(columns) != len(set(columns)):
        return {"status": "malformed_feed"}

    latest = None
    latest_rows = []
    for row in reader:
        if row["cod_estacion"] != station_code:
            continue
        if None in row or any(row[field] is None for field in FIELDS):
            return {"status": "malformed_reading"}
        stamp = row["fecha"]
        try:
            observed = datetime.fromisoformat(stamp)
        except ValueError:
            return {"status": "malformed_reading"}
        # The feed omits the zone but defines its second-resolution times as UTC.
        if (
            observed.tzinfo is not None
            or observed.isoformat(timespec="seconds") != stamp
        ):
            return {"status": "malformed_reading"}
        observed = observed.replace(tzinfo=timezone.utc)
        if latest is None or observed > latest:
            latest = observed
            latest_rows = [row]
        elif observed == latest:
            latest_rows.append(row)

    if latest is None:
        return {"status": "not_found"}
    if latest > now:
        return {"status": "future"}
    expires = latest + MAX_AGE
    if now >= expires:
        return {"status": "stale"}

    readings = set()
    for row in latest_rows:
        active = row["activa"].lower()
        if active == "false":
            return {"status": "inactive"}
        if active != "true":
            return {"status": "malformed_reading"}
        code, pollutant = row["indice"], row["debido_a"]
        # The live feed can include a blank placeholder alongside a real reading
        # for the same station and hour. Do not fall back to an earlier hour.
        if code in ("", "0") and not pollutant:
            continue
        name = row["nombre"].strip()
        if (
            code not in INDEX_CODES
            or pollutant not in POLLUTANTS
            or not name
            or not name.isprintable()
        ):
            return {"status": "malformed_reading"}
        readings.add((name, code, pollutant))

    if not readings:
        return {"status": "no_data"}
    if len(readings) != 1:
        return {"status": "ambiguous"}
    name, code, pollutant = readings.pop()
    category, partial = INDEX_CODES[code]
    return {
        "status": "ok",
        "category": category,
        "station_name": name,
        "pollutant": pollutant,
        "partial": partial,
        "observed_at": latest.isoformat(),
        "valid_until": expires.isoformat(),
    }


def parse_feed(
    body: bytes | bytearray, station_code: str, now: datetime
) -> dict[str, object]:
    """Decode a bounded feed response for either HTTP client."""
    if len(body) > MAX_BYTES:
        return {"status": "malformed_feed"}
    try:
        with io.StringIO(body.decode("utf-8-sig"), newline="") as lines:
            return parse_reading(lines, station_code, now)
    except (UnicodeError, csv.Error):
        return {"status": "malformed_feed"}


def poll(station_code: str) -> dict[str, object]:
    if not STATION_CODE.fullmatch(station_code):
        return {"status": "invalid_station"}

    feed = urlsplit(FEED)
    try:
        # HTTPSConnection verifies TLS using system CAs and does not follow redirects.
        with closing(http.client.HTTPSConnection(feed.hostname, timeout=TIMEOUT)) as conn:
            conn.request("GET", feed.path, headers={"User-Agent": USER_AGENT})
            with conn.getresponse() as response:
                if response.status != HTTPStatus.OK:
                    return {"status": "fetch_error"}
                body = response.read(MAX_BYTES + 1)
    except (OSError, http.client.HTTPException):
        return {"status": "fetch_error"}
    return parse_feed(body, station_code, datetime.now(timezone.utc))


def main(args: list[str]) -> None:
    station_code = args[0] if len(args) == 1 else "" if args else DEFAULT_STATION
    reading = poll(station_code)
    result = {
        "station_code": int(station_code) if STATION_CODE.fullmatch(station_code) else None,
        "source": FEED,
        "attribution": "MITECO – Índice Nacional de Calidad del Aire (CC BY 4.0)",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "provisional": True,
        **reading,
    }
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
