import unittest
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "custom_components/smalltv/smalltv_miteco_ica.py"
)
SPEC = spec_from_file_location("smalltv_miteco_ica", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ICA = module_from_spec(SPEC)
SPEC.loader.exec_module(ICA)

HEADER = "cod_estacion,nombre,tipo,latitud,longitud,activa,fecha,indice,debido_a\n"
NOW = datetime(2026, 11, 27, 19, 15, tzinfo=timezone.utc)


def row(
    stamp="2026-11-27T19:00:00",
    code="2",
    pollutant="NO2",
    active="true",
    station="30030007",
):
    return (
        f'{station},"SAN BASILIO, ESTACIÓN",TRAFICO,38.0,-1.1,'
        f"{active},{stamp},{code},{pollutant}\n"
    )


class MitecoIcaTests(unittest.TestCase):
    def parse(self, *rows):
        return ICA.parse_reading([HEADER, *rows], "30030007", NOW)

    def test_full_and_partial_index_are_on_the_same_six_category_scale(self):
        for code, partial in (("2", False), ("20", True), ("60", True), ("6", False)):
            with self.subTest(code=code):
                reading = self.parse(
                    row(code=code, pollutant="PM2.5"), row(station="30030015")
                )
                self.assertEqual(reading["status"], "ok")
                self.assertEqual(reading["category"], int(code[0]))
                self.assertIs(reading["partial"], partial)
                self.assertEqual(reading["pollutant"], "PM2.5")
                self.assertEqual(reading["station_name"], "SAN BASILIO, ESTACIÓN")
                self.assertEqual(reading["observed_at"], "2026-11-27T19:00:00+00:00")
                self.assertEqual(reading["valid_until"], "2026-11-27T21:00:00+00:00")

    def test_same_hour_duplicates_and_placeholders(self):
        got = self.parse(row(code="", pollutant=""), row(), row())
        self.assertEqual(got["status"], "ok")
        self.assertEqual(self.parse(row(), row(code="3"))["status"], "ambiguous")

    def test_missing_or_bad_current_hour_never_falls_back_to_previous_hour(self):
        previous = row(stamp="2026-11-27T18:00:00")
        for current, status in (
            (row(code="0", pollutant=""), "no_data"),
            (row(code="", pollutant=""), "no_data"),
            (row(active="false"), "inactive"),
            (row(code="42"), "malformed_reading"),
            (row(pollutant=""), "malformed_reading"),
            (row(stamp="2026-11-27T20:00:00"), "future"),
        ):
            with self.subTest(status=status, current=current):
                self.assertEqual(self.parse(previous, current), {"status": status})

    def test_stale_missing_and_bad_timestamps(self):
        self.assertEqual(self.parse(row(stamp="2026-11-27T17:15:00")), {"status": "stale"})
        self.assertEqual(self.parse(row(station="30030015")), {"status": "not_found"})
        self.assertEqual(self.parse(row(stamp="n/a")), {"status": "malformed_reading"})
        self.assertEqual(
            ICA.parse_reading(["wrong,header\n"], "30030007", NOW),
            {"status": "malformed_feed"},
        )

    def test_feed_decoding_and_size_limit(self):
        body = ("\ufeff" + HEADER + row()).encode("utf-8")
        expected = self.parse(row())
        self.assertEqual(ICA.parse_feed(body, "30030007", NOW), expected)
        at_limit = body.ljust(ICA.MAX_BYTES, b"\n")
        self.assertEqual(ICA.parse_feed(at_limit, "30030007", NOW), expected)
        for invalid in (at_limit + b"\n", b"\xff", (HEADER + '"').encode()):
            with self.subTest(length=len(invalid)):
                self.assertEqual(
                    ICA.parse_feed(invalid, "30030007", NOW),
                    {"status": "malformed_feed"},
                )


if __name__ == "__main__":
    unittest.main()
