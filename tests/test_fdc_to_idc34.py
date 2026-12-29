import importlib.util
import json
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).resolve().parents[1] / "agat/fdd-write-test/fdc_to_idc34.py"
SPEC = importlib.util.spec_from_file_location("fdc_to_idc34", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ConverterTest(unittest.TestCase):
    def convert(self, records, end=100000):
        records = records + [{"type": "end", "time_ns": end}]
        source = "\n".join(json.dumps(record) for record in records) + "\n"
        converter = MODULE.Converter(4000)
        converter.read(source)
        return converter

    def wdata_times(self, converter):
        times = []
        previous = 1
        for event in converter.events()[1:]:
            if event[2] != previous:
                times.append(event[0])
                previous = event[2]
        return times

    def test_masks_and_output_text(self):
        converter = self.convert([
            {"time_ns": 0, "op": "read", "address": "0xC0B9"},
            {"time_ns": 1000, "op": "read", "address": "0xC0B1"},
            {"time_ns": 1500, "op": "read", "address": "0xC0B0"},
            {"time_ns": 2000, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 3000, "op": "write", "address": "0xC0BD", "value": 0x80},
            {"time_ns": 35000, "op": "read", "address": "0xC0BE"},
            {"time_ns": 36000, "op": "read", "address": "0xC0B8"},
        ], 40000)
        self.assertEqual(converter.text(), """fdd-set 0x001 1
fdd-event 1000 0x011 1
fdd-event 1500 0x001 1
fdd-event 2000 0x101 1
fdd-event 7000 0x101 0
fdd-event 35000 0x001 0
fdd-event 36000 0x000 0
run-to 40000
""")

    def test_bits_are_msb_first(self):
        converter = self.convert([
            {"time_ns": 0, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 0, "op": "write", "address": "0xC0BD", "value": 0x80},
            {"time_ns": 32000, "op": "write", "address": "0xC0BD", "value": 0x01},
        ])
        self.assertEqual(self.wdata_times(converter), [4000, 64000])

    def test_write_request_stops_future_transitions(self):
        converter = self.convert([
            {"time_ns": 0, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 0, "op": "write", "address": "0xC0BD", "value": 0xFF},
            {"time_ns": 3000, "op": "read", "address": "0xC0BE"},
        ])
        self.assertEqual([event[0] for event in converter.events()], [0, 0, 3000])

    def test_missing_end_covers_the_last_byte(self):
        converter = MODULE.Converter(4000)
        converter.read("""{"time_ns":0,"op":"write","address":"0xC0BF","value":0}
{"time_ns":0,"op":"write","address":"0xC0BD","value":128}
""")
        self.assertEqual(converter.end_time_ns, 32000)
        self.assertIn("fdd-event 4000 0x101 0\n", converter.text())

    def test_same_timestamp_is_coalesced(self):
        converter = self.convert([
            {"time_ns": 1000, "op": "read", "address": "0xC0B1"},
            {"time_ns": 1000, "op": "read", "address": "0xC0B3"},
            {"time_ns": 1000, "op": "read", "address": "0xC0B0"},
            {"time_ns": 1000, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 1000, "op": "write", "address": "0xC0BD", "value": 0x80},
            {"time_ns": 5000, "op": "read", "address": "0xC0BE"},
        ], 8000)
        self.assertEqual(converter.text(), """fdd-set 0x001 1
fdd-event 1000 0x121 1
fdd-event 5000 0x021 0
run-to 8000
""")

    def test_packets_have_at_most_1000_events(self):
        records = []
        for index in range(1500):
            records.append({
                "time_ns": index + 1,
                "op": "read",
                "address": "0xC0B1" if index % 2 == 0 else "0xC0B0",
            })
        lines = self.convert(records, 2000).text().splitlines()
        events = [line for line in lines if line.startswith("fdd-event ")]
        self.assertEqual([int(line.split()[1]) for line in events], list(range(1, 1501)))
        self.assertEqual([line for line in lines if line.startswith("run-to ")],
            ["run-to 1000", "run-to 2000"])

    def test_ikp_overlapping_epilogue_is_preserved(self):
        converter = self.convert([
            {"time_ns": 0, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 3138223000, "op": "write", "address": "0xC0BD", "value": 0x9F},
            {"time_ns": 3138254000, "op": "write", "address": "0xC0BD", "value": 0xDE},
        ], 3138290000)
        self.assertEqual(self.wdata_times(converter), [
            3138227000, 3138239000, 3138243000, 3138247000,
            3138251000, 3138255000, 3138258000, 3138262000,
            3138270000, 3138274000, 3138278000, 3138282000,
        ])

    def test_same_time_transitions_cancel_by_parity(self):
        records = [
            {"time_ns": 0, "op": "write", "address": "0xC0BF", "value": 0},
            {"time_ns": 8000, "op": "write", "address": "0xC0BD", "value": 0x01},
            {"time_ns": 12000, "op": "write", "address": "0xC0BD", "value": 0x02},
        ]
        even = self.convert(records, 50000)
        self.assertEqual(self.wdata_times(even), [])
        records.append(
            {"time_ns": 16000, "op": "write", "address": "0xC0BD", "value": 0x04})
        odd = self.convert(records, 50000)
        self.assertEqual(self.wdata_times(odd), [40000])

    def test_second_drive_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot select drive 2"):
            self.convert([{"time_ns": 0, "op": "read", "address": "0xC0BB"}])

    def test_backward_time_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "time goes backward"):
            self.convert([
                {"time_ns": 2, "op": "read", "address": "0xC0B9"},
                {"time_ns": 1, "op": "read", "address": "0xC0B9"},
            ])


if __name__ == "__main__":
    unittest.main()
