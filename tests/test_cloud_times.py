from datetime import datetime, timezone
import unittest
from jobradar.iso_time import read_timestamp


class CloudTimes(unittest.TestCase):
    def test_exact_production_input(self):
        self.assertEqual(read_timestamp("2026-12-25T11:26:03.32741+00:00"),
                         datetime(2026,12,25,11,26,3,327410,tzinfo=timezone.utc))

    def test_supported_fractions_and_zone(self):
        for digits in ("1","12","123","1234","12345","123456"):
            self.assertEqual(read_timestamp("2026-12-25T11:26:03."+digits+"Z").microsecond,
                             int(digits.ljust(6,"0")))
        self.assertEqual(read_timestamp("2026-12-25T12:26:03+01:00"), read_timestamp("2026-12-25T11:26:03Z"))
        for value in (None, "", "2026-12-25", "2026-12-25T11:26:03.33", "bad"):
            with self.assertRaises(ValueError):
                read_timestamp(value)


if __name__=='__main__':
    unittest.main()
