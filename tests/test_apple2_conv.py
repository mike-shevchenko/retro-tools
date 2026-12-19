"""
Tests for apple2_conv.py, on disks made up here, since the contents of real disks may
be copyrighted:

- A disk of made-up sectors, each holding its track and DOS 3.3 sector number, then bytes that
  step by 37, so that each sector holds nearly every value and no two sectors match.
- A DOS 3.3 disk with one file, a two-line Applesoft program written here, for what needs a
  disk's catalog. It holds no DOS, so it doesn't boot; booted from another disk, DOS lists it
  and runs the program.
- Fields worked out by hand from the formats, as every real disk checked has them.

Run from the repository root as "python -m unittest discover tests".
"""
# Written with the help of Claude Opus 5.5.

import contextlib
import functools
import io
import json
import os
import random
import shutil
import stat
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import apple2_conv as tool  # noqa: E402

TRACK_BYTES = 16 * 256
NIB_TRACK_BYTES = 6656


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)


def sector_bytes(track, sector):
    """A made-up sector: its track and DOS 3.3 sector number, then bytes that step by 37."""
    start = track * 16 + sector
    return bytes([track, sector]) + bytes((start + 37 * i) % 256 for i in range(254))


def made_up_dsk(tracks=35):
    return b"".join(sector_bytes(t, s) for t in range(tracks) for s in range(16))


def dsk_sector(dsk, track, physical_sector):
    offset = track * TRACK_BYTES + tool.DOS_ORDER[physical_sector] * 256
    return dsk[offset:offset + 256]


@functools.lru_cache(maxsize=None)
def made_up_disk(volume=254):
    """The made-up disk's sectors, each with the volume number."""
    return tool.with_volume(tool.read_image(made_up_dsk(), "dsk", "x")[0], volume)


@functools.lru_cache(maxsize=None)
def made_up_nic():
    return tool.nic_bytes(made_up_disk())


@functools.lru_cache(maxsize=None)
def made_up_tracks():
    return tool.tracks_of_sector_disk(made_up_disk())


def applesoft(*lines):
    """An Applesoft program as BASIC keeps it in memory from $801 on: for each line the address
    of the next one, its number, its tokens and a 0; two 0s after the last line."""
    program = bytearray()
    for number, tokens in lines:
        line = struct.pack("<H", number) + tokens + b"\0"
        program += struct.pack("<H", 0x801 + len(program) + 2 + len(line)) + line
    return bytes(program) + b"\0\0"


# 10 PRINT "HELLO FROM A MADE-UP DISK" and 20 END; PRINT is the token BA, END the token 80.
HELLO = applesoft((10, b"\xBA\"HELLO FROM A MADE-UP DISK\""), (20, b"\x80"))


def dos33_dsk(volume=254):
    """A DOS 3.3 disk of 35 tracks with one file, HELLO, the Applesoft program above: its VTOC
    and catalog on track 17, the file's track/sector list and its sector of data on track 18,
    every other sector zero."""
    image = bytearray(35 * TRACK_BYTES)

    def put(track, sector, data):
        offset = track * TRACK_BYTES + sector * 256
        image[offset:offset + len(data)] = data

    vtoc = bytearray(256)
    vtoc[1:4] = bytes([17, 15, 3])  # the catalog's first track and sector, the DOS release
    vtoc[6] = volume
    vtoc[0x27] = 122  # track/sector pairs in a list
    vtoc[0x30:0x32] = bytes([18, 1])  # the track allocated last, and the way onward
    vtoc[0x34:0x38] = bytes([35, 16, 0, 1])  # tracks, sectors a track, 256 bytes a sector
    for track in range(35):
        # A bit for each free sector, 15 to 0: the catalog takes track 17, the file two sectors.
        free = {17: 0x0000, 18: 0x3FFF}.get(track, 0xFFFF)
        vtoc[0x38 + 4 * track:0x3A + 4 * track] = free.to_bytes(2, "big")
    put(17, 0, vtoc)
    for sector in range(15, 0, -1):
        put(17, sector, bytes([0, 17, sector - 1]) if sector > 1 else bytes(3))
    name = bytes(c | 0x80 for c in b"HELLO".ljust(30))
    put(17, 15, bytes([0, 17, 14]) + bytes(8) + bytes([18, 15, 0x02]) + name + b"\x02\x00")
    put(18, 15, bytes(12) + bytes([18, 14]))  # the track/sector list
    put(18, 14, struct.pack("<H", len(HELLO)) + HELLO)
    return bytes(image)


def hfe_of_cells(tracks, encoding=0xFF, rate=250):
    """An HFE version 1 of tracks given as strings of cells, as other converters write them."""
    track_list = bytearray()
    body = bytearray()
    for cells in tracks:
        data = tool.hfe_bytes_of_cells(cells + "0" * (-len(cells) % 8))
        track_list += struct.pack("<HH", 2 + len(body) // 512, 2 * len(data))
        for k in range(0, len(data), 256):
            body += data[k:k + 256].ljust(512, b"\x88")
    header = bytearray(tool.hfe_header(len(tracks), rate, 1))
    header[11] = encoding
    return bytes(header) + bytes(track_list).ljust(512, b"\xFF") + bytes(body)


def track_sectors(disk, track):
    """The sectors read from a track of a TrackDisk, by physical number."""
    return tool.read_track(tool.read_latch(disk.tracks[track])[0], track).sectors


class ToolTest(unittest.TestCase):
    """A test with a folder of its own, and the tool run as from the command line."""

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory)

    def path(self, name):
        return os.path.join(self.directory, name)

    def make(self, name, data):
        """Write a file into the test's folder; return its path."""
        path = self.path(name)
        write(path, data)
        return path

    def run_tool(self, *args):
        """Run the tool; return its exit status and all it printed, its lines, which the tool
        wraps, joined."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status = tool.main(list(args))
        return status, " ".join(output.getvalue().split())

    def converted(self, source, target, *options):
        """Run a conversion that must succeed; return the target's bytes."""
        status, output = self.run_tool(*options, source, target)
        self.assertEqual(status, 0, output)
        return read(tool.target_of(source, target))


class CodeTest(unittest.TestCase):

    def test_4_and_4_round_trip(self):
        for value in range(256):
            odd, even = tool.encode_4_and_4(value)
            self.assertEqual(odd & 0xAA, 0xAA)
            self.assertEqual(even & 0xAA, 0xAA)
            self.assertEqual(tool.decode_4_and_4(odd, even), value)

    def test_nibbles_are_the_bytes_the_rules_allow(self):
        def allowed(byte):
            bits = format(byte, "08b")
            return (bits[0] == "1" and "000" not in bits and bits.count("00") <= 1
                and "11" in bits[1:] and byte not in (0xAA, 0xD5))
        self.assertEqual(tool.NIBBLE_OF_SIX_BITS, bytes(b for b in range(256) if allowed(b)))

    def test_6_and_2_round_trip(self):
        rng = random.Random(1)
        for _ in range(50):
            data = bytes(rng.randrange(256) for _ in range(256))
            field = tool.encode_6_and_2(data)
            self.assertEqual(len(field), tool.DATA_NIBBLES)
            self.assertEqual(tool.decode_6_and_2(field), data)

    def test_spare_pairs_are_0_or_as_given(self):
        data = bytes([0x01, 0x02]) + bytes(254)
        self.assertEqual(tool.spare_pairs(tool.encode_6_and_2(data)), (0, 0))
        self.assertEqual(tool.spare_pairs(tool.encode_6_and_2(data, (2, 1))), (2, 1))
        self.assertEqual(tool.decode_6_and_2(tool.encode_6_and_2(data, (3, 3))), data)

    def test_bad_checksum_is_rejected(self):
        field = bytes([tool.NIBBLE_OF_SIX_BITS[0]] * tool.DATA_NIBBLES)
        self.assertEqual(tool.decode_6_and_2(field), bytes(256))
        self.assertIsNone(tool.decode_6_and_2(field[:-1] + b"\x97"))
        self.assertIsNone(tool.decode_6_and_2(field[:-1] + b"\x00"))

    def test_latch_skips_leading_zeros(self):
        bits = "0011111111010101010"
        self.assertEqual(tool.read_latch(bits), (b"\xFF\xAA", [2, 11]))

    def test_latch_falls_into_step_on_sync_bytes(self):
        # Started one bit into a byte, the latch reads it wrong, then sync bytes set it right.
        bits = "1" + "1111111100" * 5 + tool.bits_of_bytes(b"\xD5\xAA\x96") + "1111111100" * 5
        nibbles, _ = tool.read_latch(bits[3:] + bits[:3])
        self.assertIn(b"\xFF\xD5\xAA\x96\xFF", nibbles)

    def test_hfe_cells_of_bits(self):
        def cells(byte):
            return tool.hfe_bytes_of_cells(
                tool.bits_of_bytes(bytes([byte])).translate(tool.CELLS_OF_BITS))
        self.assertEqual(cells(0x00), b"\x00\x00")
        self.assertEqual(cells(0xFF), b"\xAA\xAA")
        self.assertEqual(cells(0x80), b"\x02\x00")
        self.assertEqual(cells(0x01), b"\x00\x80")


class KnownFieldTest(unittest.TestCase):
    """Fields and records worked out by hand, as every real disk checked has them."""

    def test_address_field(self):
        # Volume 254 is FF FE in 4-and-4, track 0 and sector 0 are AA AA, the checksum FF FE.
        self.assertEqual(tool.address_field(254, 0, 0),
            bytes.fromhex("d5aa96 fffe aaaa aaaa fffe deaaeb"))

    def test_data_field_of_zeros(self):
        self.assertEqual(tool.data_field(bytes(256)),
            b"\xD5\xAA\xAD" + b"\x96" * 343 + b"\xDE\xAA\xEB")

    def test_data_field_of_ones(self):
        # Of every byte 01 the low pair, swapped, is 2: three of them make 42 in values 0 to 83,
        # two make 10 in values 84 and 85, and the top values are 0. Each XORed with the one
        # before, that is 42, 0 83 times, 32, 0, 10, then 0 255 times and as the checksum.
        self.assertEqual(tool.encode_6_and_2(b"\x01" * 256),
            b"\xE6" + b"\x96" * 83 + b"\xD6\x96\xAC" + b"\x96" * 256)

    def test_nic_record(self):
        record = made_up_nic()[:512]  # track 0, physical sector 0
        self.assertEqual(record[:34], b"\xFF" * 22 + bytes.fromhex("03fcff3fcff3fcff3fcff3fc"))
        self.assertEqual(record[34:48], tool.address_field(254, 0, 0))
        self.assertEqual(record[48:53], b"\xFF" * 5)
        self.assertEqual(record[53:402], tool.data_field(sector_bytes(0, 0)))
        self.assertEqual(record[402:416], b"\xFF" * 14)
        self.assertEqual(record[416:], bytes(96))


class RoundTripTest(ToolTest):
    """The made-up disk through every format and back."""

    def test_every_format_and_back(self):
        dsk = made_up_dsk()
        source = self.make("DISK.dsk", dsk)
        for middle in ("do", "po", "nib", "nic", "hfe"):
            between = self.path("between.%s" % middle)
            self.converted(source, between)
            self.assertEqual(self.converted(between, self.path("back_%s.dsk" % middle)), dsk,
                middle)
            if middle in ("do", "po"):
                continue
            for other in ("nib", "nic", "hfe"):
                if other != middle:
                    again = self.path("again_%s.%s" % (middle, other))
                    self.converted(between, again)
                    self.assertEqual(self.converted(again, self.path("back_%s_%s.dsk"
                        % (middle, other))), dsk, (middle, other))

    def test_nic_hfe_nic_byte_for_byte(self):
        nic = self.make("DISK.nic", made_up_nic())
        self.converted(nic, "hfe")
        self.assertEqual(self.converted(self.path("DISK.hfe"), self.path("again.nic")),
            made_up_nic())

    def test_forty_tracks(self):
        dsk = made_up_dsk(tracks=40)
        source = self.make("DISK40.dsk", dsk)
        nic = self.converted(source, "nic")
        self.assertEqual(len(nic), 40 * 16 * 512)
        self.assertEqual(self.converted(self.path("DISK40.nic"), self.path("back.dsk")), dsk)

    def test_nib_and_hfe_go_across_bit_for_bit(self):
        nib = self.converted(self.make("DISK.nic", made_up_nic()), "nib")
        self.converted(self.path("DISK.nib"), self.path("again.hfe"))
        self.assertEqual(self.converted(self.path("again.hfe"), self.path("again.nib")), nib)

    def test_basic_program_goes_through(self):
        dsk = dos33_dsk()
        source = self.make("HELLO.dsk", dsk)
        for target in ("HELLO.nic", "HELLO.hfe", "HELLO.nib"):
            self.converted(source, self.path(target))
            self.assertEqual(self.converted(self.path(target), self.path(target + ".dsk")), dsk)
        program = dsk[18 * TRACK_BYTES + 14 * 256:][:2 + len(HELLO)]
        self.assertEqual(program[2:], HELLO)
        self.assertIn(b"HELLO FROM A MADE-UP DISK", program)


class SectorImageTest(ToolTest):

    def test_po_holds_physical_sectors_in_prodos_order(self):
        dsk = made_up_dsk()
        po = self.converted(self.make("DISK.dsk", dsk), "po")
        for track in (0, 34):
            for physical in range(16):
                offset = track * TRACK_BYTES + tool.PRODOS_ORDER[physical] * 256
                self.assertEqual(po[offset:offset + 256], dsk_sector(dsk, track, physical))

    def test_dsk_in_prodos_order_is_read_as_po(self):
        po = bytearray(made_up_dsk())
        # The header of a ProDOS volume directory, where a .po keeps block 2.
        header = bytearray(512)
        header[2] = 3  # the directory's next block, which ProDOS always puts after it
        header[4] = 0xF0 | 4
        header[5:9] = b"TEST"
        header[0x23], header[0x24] = 0x27, 0x0D
        struct.pack_into("<HH", header, 0x27, 6, 280)
        po[1024:1536] = header
        source = self.make("PRODOS.dsk", po)
        status, output = self.run_tool(source, self.path("back.po"))
        self.assertEqual(status, 0, output)
        self.assertIn("read as a .po", output)
        self.assertEqual(read(self.path("back.po")), bytes(po))

    def test_agat_label_stays_with_sector_images_only(self):
        label = b"AGAT-DISK" + bytes(103) + b"NAME".ljust(16, b"\0")
        source = self.make("LABEL.dsk", made_up_dsk() + label)
        status, output = self.run_tool(source, "po")
        self.assertEqual(status, 0, output)
        self.assertIn("Agat label \"NAME\"", output)
        self.assertEqual(self.converted(self.path("LABEL.po"), self.path("back.dsk")),
            read(source))
        status, output = self.run_tool(source, "nic")
        self.assertEqual(status, 0, output)
        self.assertIn("its Agat label has no place in a .nic", output)

    def test_volume_comes_from_option_catalog_or_default(self):
        cases = ((dos33_dsk(9), (), 9), (dos33_dsk(9), ("--volume", "7"), 7),
            (made_up_dsk(), (), 254))
        for number, (dsk, options, volume) in enumerate(cases):
            source = self.make("DISK%d.dsk" % number, dsk)
            nic = tool.read_image(self.converted(source, "nic", *options), "nic", "x")[0]
            self.assertEqual({s.volume for s in track_sectors(nic, 3).values()}, {volume})

    def test_catalog_is_told(self):
        status, output = self.run_tool(self.make("HELLO.dsk", dos33_dsk()), "nic")
        self.assertEqual(status, 0, output)
        self.assertIn("a DOS 3.3 disk of volume 254", output)


class NibTest(ToolTest):

    def test_tracks_are_sdisk_tracks_filled_up_with_ff_before_sector_0(self):
        nib = self.converted(self.make("DISK.nic", made_up_nic()), "nib")
        self.assertEqual(len(nib), 35 * NIB_TRACK_BYTES)
        for track in (0, 17):
            nibbles = tool.read_latch(made_up_tracks().tracks[track])[0]
            self.assertEqual(len(nibbles), 6608)
            at = len(nibbles) - 14  # where the gap before sector 0 begins
            self.assertEqual(nib[track * NIB_TRACK_BYTES:(track + 1) * NIB_TRACK_BYTES],
                nibbles[:at] + b"\xFF" * 48 + nibbles[at:])

    def test_runs_of_ff_in_data_are_no_gap(self):
        # Bytes 00 and FC by turns make a data field of FF nibbles, longer than any gap.
        dsk = bytearray(made_up_dsk())
        dsk[:256] = bytes([0x00, 0xFC] * 128)
        source = self.make("FF.dsk", dsk)
        self.converted(source, "nib")
        self.assertEqual(self.converted(self.path("FF.nib"), self.path("back.dsk")), dsk)

    def test_agat_layout_is_read(self):
        # 128 FF, then for each sector its address field, 5 FF, its data field and 40 FF.
        image = bytearray()
        for track in range(35):
            image += b"\xFF" * 128
            for number in range(16):
                image += (tool.address_field(254, track, number) + b"\xFF" * 5
                    + tool.data_field(made_up_disk().sectors[track][number].data)
                    + b"\xFF" * 40)
        source = self.make("AGAT.nib", image)
        self.assertEqual(self.converted(source, self.path("back.dsk")), made_up_dsk())
        self.assertEqual(self.converted(source, self.path("again.nib")), bytes(image))


class HfeTest(ToolTest):

    def test_header_and_cells(self):
        hfe = self.converted(self.make("DISK.nic", made_up_nic()), "hfe", "--rate", "300")
        header = hfe[:512]
        self.assertEqual(header[:8], b"HXCPICFE")
        self.assertEqual(header[9], 35)  # tracks
        self.assertEqual(header[10], 1)  # sides
        self.assertEqual(struct.unpack_from("<H", header, 12)[0], 300)  # rate
        self.assertEqual(header[21], 0)  # single step off
        self.assertEqual(header[26:], b"\xFF" * (512 - 26))
        # Each track from block 2 on, 52 blocks of a side's 256 bytes and the unused side's.
        self.assertEqual(struct.unpack_from("<HH", hfe, 512 + 4 * 3), (2 + 3 * 52, 26624))
        # A track starts with 22 bytes FF, a 1 being "01", so cells AA, LSB first.
        self.assertEqual(hfe[1024:1024 + 44], b"\xAA" * 44)
        self.assertEqual(hfe[1024 + 256:1024 + 512], b"\x88" * 256)

    def test_other_converters_hfe_is_read(self):
        bits = made_up_tracks().tracks
        # As the HxC software writes: a 1 as "10", encoding 7, 255 kbit/s.
        hxc = hfe_of_cells([t.translate(str.maketrans({"0": "00", "1": "10"})) for t in bits],
            encoding=7, rate=255)
        # As Greaseweazle writes: shorter tracks, 256 kbit/s; here 8 bytes FF less a sector.
        short = [t.replace("1" * 8 * 22, "1" * 8 * 14) for t in bits]
        gw = hfe_of_cells([t.translate(tool.CELLS_OF_BITS) for t in short], rate=256)
        for name, image in (("HXC.hfe", hxc), ("GW.hfe", gw)):
            self.assertEqual(self.converted(self.make(name, image), "dsk"), made_up_dsk(), name)

    def test_spare_pairs_stay_as_the_source_has_them(self):
        disk = made_up_disk()
        filled = tool.SectorDisk([[sector._replace(spare=(2, 1)) for sector in sectors]
            for sectors in disk.sectors])
        source = self.make("DOS.hfe", tool.hfe_bytes(tool.tracks_of_sector_disk(filled), 250))
        nic = tool.read_image(self.converted(source, "nic"), "nic", "x")[0]
        self.assertEqual({s.spare for s in track_sectors(nic, 9).values()}, {(2, 1)})

    def test_version_3_opcodes_are_done(self):
        cells, random_bytes = tool.cells_of_v3_bytes(
            bytes([0x8F, 0xAA, 0x4F, 0x48, 0x0F, 0x55, 0xCF, 0xC0, 0x77, 0x2F]))
        # C0, bit-reversed, is 3: the three first cells of the byte after are skipped.
        self.assertEqual(cells, "01010101" + "10101010" + "01110" + "00000000")
        self.assertEqual(random_bytes, 1)

    def test_version_3_file_is_read(self):
        v1 = tool.hfe_bytes(made_up_tracks(), 250)
        # The same tracks as version 3, each opening with an index mark and a do-nothing.
        body = bytearray()
        track_list = bytearray()
        for bits in made_up_tracks().tracks:
            cells = b"\x8F\x0F" + tool.hfe_bytes_of_cells(bits.translate(tool.CELLS_OF_BITS))
            track_list += struct.pack("<HH", 2 + len(body) // 512, 2 * len(cells))
            for k in range(0, len(cells), 256):
                body += cells[k:k + 256].ljust(512, b"\x88")
        v3 = b"HXCHFEV3" + v1[8:512] + bytes(track_list).ljust(512, b"\xFF") + bytes(body)
        self.assertEqual(self.converted(self.make("V3.hfe", v3), "dsk"), made_up_dsk())

    def test_cells_off_their_pairs_are_counted_by_a_clock(self):
        bits = made_up_tracks().tracks[5]
        rng = random.Random(5)
        for cells_a_bit in (1.96, 2.04):
            cells = ["0"] * int(len(bits) * cells_a_bit + 8)
            for i, bit in enumerate(bits):
                if bit == "1":
                    cells[int(round(i * cells_a_bit + 1 + rng.uniform(-0.1, 0.1)))] = "1"
            back = tool.bits_of_cells("".join(cells))
            reading = tool.read_track(tool.read_latch(back)[0], 5)
            self.assertTrue(reading.is_standard(), (cells_a_bit, reading.faults))

    def test_write_splices_shift_pairs(self):
        # Half the track with reversals in the first cell of each pair, half in the second.
        cells = made_up_tracks().tracks[7].translate(tool.CELLS_OF_BITS)
        middle = len(cells) // 2
        cells = cells[1:middle + 1] + cells[middle:]
        reading = tool.read_track(tool.read_latch(tool.bits_of_cells(cells))[0], 7)
        self.assertEqual(len(reading.sectors), 16, reading.faults)

    def test_fm_hfe_is_refused(self):
        hfe = bytearray(tool.hfe_bytes(made_up_tracks(), 250))
        hfe[11] = 2  # FM
        status, output = self.run_tool(self.make("FM.hfe", hfe), "dsk")
        self.assertEqual(status, 2)
        self.assertIn("FM (track encoding 2)", output)
        self.assertFalse(os.path.exists(self.path("FM.dsk")))

    def test_mfm_cells_of_unknown_encoding_are_refused(self):
        hfe = bytearray(tool.hfe_bytes(made_up_tracks(), 250))
        # Track 0, side 0, as cells 10010010..., never four 0 cells in a row.
        for block in range(1024, 1024 + 26624, 512):
            hfe[block:block + 256] = b"\x49" * 256
        status, output = self.run_tool(self.make("MFM.hfe", hfe), "dsk")
        self.assertEqual(status, 2)
        self.assertIn("holds no Apple2 GCR", output)


class FaultTest(ToolTest):
    """Tracks that are not standard: what the tool says, and what --salvage does."""

    def damaged_nic(self):
        nic = bytearray(made_up_nic())
        track, record = 17, 5
        # Flip a bit in the data field, which starts at byte 53 of a record.
        nic[(track * 16 + record) * 512 + 200] ^= 0x10
        return self.make("DAMAGED.nic", nic)

    def test_damaged_sector_goes_across_as_it_is(self):
        status, output = self.run_tool(self.damaged_nic(), "hfe")
        self.assertEqual(status, 0, output)
        self.assertIn("these go across as they are", output)
        self.assertIn("track 17: sector 5: its data field", output)
        self.assertIn("verified: 559 sectors and the nibbles of every track", output)

    def test_damaged_sector_keeps_a_sector_image_from_being_made(self):
        status, output = self.run_tool(self.damaged_nic(), "dsk")
        self.assertEqual(status, 2)
        self.assertIn("can't become a .dsk", output)
        self.assertIn("track 17: sector 5: its data field", output)
        self.assertIn("--salvage", output)
        self.assertFalse(os.path.exists(self.path("DAMAGED.dsk")))

    def test_salvage_writes_zeros_for_what_cant_be_read(self):
        dsk = self.converted(self.damaged_nic(), "dsk", "--salvage")
        expected = bytearray(made_up_dsk())
        offset = 17 * TRACK_BYTES + tool.DOS_ORDER[5] * 256
        expected[offset:offset + 256] = bytes(256)
        self.assertEqual(dsk, bytes(expected))

    def test_blank_tracks_past_the_35th_are_left_out(self):
        nib = tool.nib_bytes(made_up_tracks())
        source = self.make("FORTY.nib", nib + b"\xFF" * 5 * NIB_TRACK_BYTES)
        status, output = self.run_tool(source, "dsk")
        self.assertEqual(status, 0, output)
        self.assertIn("tracks 35 to 39 hold no fields at all", output)
        self.assertEqual(read(self.path("FORTY.dsk")), made_up_dsk())

    def test_dos_3_2_tracks_are_named(self):
        nibbles = (b"\xFF" * 40 + b"\xD5\xAA\xB5" + b"\xAA" * 8 + b"\xDE\xAA\xEB") * 13
        reading = tool.read_track(nibbles, 0)
        self.assertIn("DOS 3.2", reading.faults[0])

    def test_wrong_track_number_is_a_fault(self):
        bits = tool.track_of_sectors(4, made_up_disk().sectors[3])  # track 3's, numbered 4
        reading = tool.read_track(tool.read_latch(bits)[0], 3)
        self.assertEqual(len(reading.sectors), 16)
        self.assertIn("sector 0: its address field says track 4", reading.faults)


class CommandLineTest(ToolTest):

    def test_extension_alone_takes_the_source_name(self):
        source = self.make("GAME.NIC", made_up_nic())
        for target, name in (("hfe", "GAME.hfe"), (".DSK", "GAME.DSK")):
            status, output = self.run_tool(source, target)
            self.assertEqual(status, 0, output)
            self.assertIn(name, os.listdir(self.directory))

    def test_several_sources(self):
        first = self.make("ONE.nic", made_up_nic())
        second = self.make("TWO.dsk", made_up_dsk())
        status, output = self.run_tool(first, second, "nib")
        self.assertEqual(status, 0, output)
        self.assertTrue(os.path.exists(self.path("ONE.nib")))
        self.assertTrue(os.path.exists(self.path("TWO.nib")))
        status, output = self.run_tool(first, second, self.path("x.nib"))
        self.assertEqual(status, 2)
        self.assertIn("give the target as an extension alone", output)

    def test_targets_that_name_no_format_are_refused(self):
        source = self.make("DISK.nic", made_up_nic())
        for target in ("out", "out.txt"):
            status, output = self.run_tool(source, self.path(target))
            self.assertEqual(status, 2)
            self.assertIn("names no format", output)
        status, output = self.run_tool(source)
        self.assertEqual(status, 2)
        self.assertIn("give a target", output)

    def test_input_is_not_written_over(self):
        victim = self.make("image.hfe", made_up_nic())
        status, output = self.run_tool(victim, "hfe")
        self.assertEqual(status, 2)
        self.assertIn("would be written over itself", output)
        self.assertEqual(read(victim), made_up_nic())

    def test_wrong_size_is_explained_without_writing(self):
        source = self.make("short.nic", made_up_nic()[:-1])
        status, output = self.run_tool(source, "hfe")
        self.assertEqual(status, 2)
        self.assertIn("286'720 for 35 tracks", output)
        self.assertFalse(os.path.exists(self.path("short.hfe")))

    def test_size_of_another_format_is_named(self):
        source = self.make("WRONG.dsk", made_up_nic())
        status, output = self.run_tool(source, "nib")
        self.assertEqual(status, 2)
        self.assertIn("Its size is that of a .nic of 35 tracks", output)

    def test_missing_file_is_reported_without_traceback(self):
        status, output = self.run_tool(self.path("missing.nic"), "hfe")
        self.assertEqual(status, 2)
        self.assertIn("missing.nic", output)
        self.assertNotIn("Traceback", output)

    def test_options_that_dont_fit_are_explained(self):
        dsk = self.make("DISK.dsk", made_up_dsk())
        nic = self.make("DISK.nic", made_up_nic())
        cases = (
            (("--volume", "7", nic, "hfe"), "keeps the address fields"),
            (("--volume", "7", dsk, "po"), "no place for the volume number"),
            (("--rate", "300", dsk, "nic"), "sets the bit rate that an .hfe records"),
            (("--salvage", dsk, "nic"), "holds sectors already"),
            (("--salvage", nic, "hfe"), "nothing is decoded"),
            (("--dry-run", "--no-verify", dsk, "nic"), "would do nothing"),
        )
        for args, phrase in cases:
            status, output = self.run_tool(*args)
            self.assertEqual(status, 2, args)
            self.assertIn(phrase, output, args)
        self.assertEqual(sorted(os.listdir(self.directory)), ["DISK.dsk", "DISK.nic"])

    def test_dry_run_writes_nothing(self):
        source = self.make("DISK.dsk", made_up_dsk())
        status, output = self.run_tool("-n", source, "hfe")
        self.assertEqual(status, 0, output)
        self.assertIn("would be written", output)
        self.assertEqual(os.listdir(self.directory), ["DISK.dsk"])

    def test_backups(self):
        source = self.make("DISK.dsk", made_up_dsk())
        target, backup = self.path("DISK.nic"), self.path("DISK.nic.BAK")
        status, output = self.run_tool(source, "nic")
        self.assertEqual(status, 0, output)
        first = read(target)
        # Again: the old target becomes the backup, whatever it holds.
        status, output = self.run_tool("--volume", "1", source, "nic")
        self.assertEqual(status, 0, output)
        self.assertIn("the old one renamed to", output)
        self.assertEqual(read(backup), first)
        # Once more, the backup's name taken: refused before converting, a dry run too.
        second = read(target)
        for options in ((), ("--dry-run",)):
            status, output = self.run_tool(*options, "--volume", "2", source, "nic")
            self.assertEqual(status, 2)
            self.assertIn("exists, and so does", output)
            self.assertIn("move one of them away", output)
            self.assertNotIn("sector image", output)
            self.assertEqual((read(target), read(backup)), (second, first))

    def test_image_that_would_differ_is_not_written(self):
        source = self.make("DISK.nic", made_up_nic())
        original = tool.hfe_bytes

        def wrong(disk, rate):
            return original(tool.TrackDisk(disk.tracks[:1] + disk.tracks[:-1]), rate)

        tool.hfe_bytes = wrong
        try:
            status, output = self.run_tool(source, "hfe")
        finally:
            tool.hfe_bytes = original
        self.assertEqual(status, 1)
        self.assertIn("not written", output)
        self.assertIn("track 1: sectors 0 to 15 differ", output)
        self.assertFalse(os.path.exists(self.path("DISK.hfe")))


def dos_put(image, track, sector, at, data):
    """Put data into a DOS-ordered image, at a byte of a sector as DOS numbers it."""
    offset = (track * 16 + sector) * 256 + at
    image[offset:offset + len(data)] = data


# The Agat's codes of some Cyrillic words: IGRY, ZAYATS and MORKOVKA.
GAMES = bytes([0xE9, 0xE7, 0xF2, 0xF9])
HARE = bytes([0xFA, 0xE1, 0xF1, 0xE3])
CARROT = bytes([0xED, 0xEF, 0xF2, 0xEB, 0xEF, 0xF7, 0xEB, 0xE1])


def agat_dos_dsk():
    """dos33_dsk() with a directory as the Agat's DOS keeps one, GAMES in Cyrillic, which holds
    a text file, HARE, of one line, CARROT: the directory's catalog on track 19, sector 15,
    starting with the entry back to the catalog above, the file's track/sector list on sector
    14 and its text on 13."""
    image = bytearray(dos33_dsk())
    dos_put(image, 17, 15, 0x0B + 35, bytes([19, 15, 0xFF]) + GAMES.ljust(30, b"\xA0")
        + b"\x01\x00")
    dos_put(image, 19, 15, 0x0B, bytes([17, 15, 0xFF]) + bytes([0xA0] * 30) + b"\x01\x00")
    dos_put(image, 19, 15, 0x0B + 35, bytes([19, 14, 0x00]) + HARE.ljust(30, b"\xA0")
        + b"\x01\x00")
    dos_put(image, 19, 14, 0x0C, bytes([19, 13]))
    dos_put(image, 19, 13, 0, CARROT + b"\x8D\x00")
    return bytes(image)


def chars(*codes):
    """A string of characters by their code points, which keeps this file ASCII."""
    return "".join(map(chr, codes))


class AgatCharsTest(unittest.TestCase):

    def test_codes(self):
        self.assertEqual(len(tool.AGAT_CHARS), 256)
        # Cyrillic capitals and small letters, Latin ones, the dollar sign, two spaces
        self.assertEqual(tool.agat_text(bytes([0xE0, 0xFF, 0x60, 0x7F])),
            chars(0x42E, 0x42A, 0x44E, 0x44A))
        self.assertEqual(tool.agat_text(bytes([0xC1, 0x41, 0xA4, 0x20, 0x30])),
            "Aa$  ")
        # A heavy arc as a light one, a degree sign, a low ring, a face and a creature as
        # empty squares, and the suits outlined
        self.assertEqual(tool.agat_text(bytes([0x31, 0x9B, 0x9C, 0x80, 0x96])),
            chars(0x256D, 0xB0, 0x2F3, 0x25A1, 0x25A1))
        self.assertEqual(tool.agat_text(bytes(range(0x91, 0x95))),
            chars(0x2664, 0x2667, 0x2662, 0x2661))

    def test_no_emoji(self):
        # Characters of the Emoji property, which some fonts draw in color.
        emoji = set(range(0x2194, 0x219A)) | {0x2660, 0x2663, 0x2665, 0x2666, 0x263A, 0x25AA,
            0x25AB} | set(range(0x25FB, 0x25FF)) | set(range(0x2B05, 0x2B08))
        self.assertFalse(emoji & {ord(char) for char in tool.AGAT_CHARS})


class HexdumpTest(unittest.TestCase):

    def test_form(self):
        self.assertEqual(tool.hexdump(b"AGAT-DISK\x01\x05\x00\x00\x0a\xf4 ",
            char=tool.label_char), ["00000000  41 47 41 54 2d 44 49 53  4b 01 05 00 00 0a f4 20"
            "  |AGAT-DISK....." + chars(0x407) + " |"])
        self.assertEqual(tool.hexdump(b"\xc8\xc9\x00", 0x11010),
            ["00011010  c8 c9 00  |HI.|"])

    def test_round_trip(self):
        data = bytes(range(256)) * 2
        chunks = tool.parse_hexdump("\n".join(tool.hexdump(data, 0x11000)), "x")
        self.assertEqual(chunks[0][0], 0x11000)
        self.assertEqual(b"".join(chunk for _, chunk in chunks), data)

    def test_comments_and_bad_lines(self):
        self.assertEqual(tool.parse_hexdump("# a comment\n\n00000010  01 02  |..|\n", "x"),
            [(16, b"\x01\x02")])
        with self.assertRaises(tool.Failure):
            tool.parse_hexdump("00000000  1 2\n", "x")


class BasicListingTest(unittest.TestCase):

    def test_applesoft(self):
        self.assertEqual(tool.basic_listing(struct.pack("<H", len(HELLO)) + HELLO),
            "10 PRINT \"HELLO FROM A MADE-UP DISK\"\n20 END\n")

    def test_agat_long_names(self):
        # Line 10 PRINT and a long name, the first of the table after the program; the file's
        # length takes in the table and its size, which ends the file.
        program = struct.pack("<HH", 0x0808, 10) + bytes([0xBA, 0x01, 0x01, 0x00]) + b"\0\0"
        table = b"LONGNAM" + bytes([ord("E") | 0x80]) + b"\0"
        size = 2 + len(program) + len(table) + 2
        data = struct.pack("<H", size) + program + table + struct.pack("<H", len(table) - 1)
        self.assertEqual(tool.basic_listing(data), "10 PRINT LONGNAME\n")


class BasicTokenizerTest(unittest.TestCase):
    """The Agat-7 ROM tokenizer rules, checked against its byte encodings."""

    def body(self, source):
        return tool.basic_tokenize(source, "agat7")[2:]

    def test_spaces_outside_strings_are_skipped(self):
        self.assertEqual(self.body('10  PRINT  "A B" : A = 1\n'),
            bytes.fromhex("10 08 0a 00 ba 22 41 20 42 22 3a 41 d0 31 00 00 00"))

    def test_question_mark_is_print(self):
        self.assertEqual(self.body('10 ? "HI"\n'),
            bytes.fromhex("0b 08 0a 00 ba 22 48 49 22 00 00 00"))

    def test_string_case_is_preserved(self):
        source = '10 PRINT "priwet kiber-muze` ot MWS CLOUD!"\n'
        self.assertEqual(self.body(source), bytes.fromhex(
            "29 08 0a 00 ba 22 70 72 69 77 65 74 20 6b 69 62 65 72 2d 6d 75 7a 65"
            " 60 20 6f 74 20 4d 57 53 20 43 4c 4f 55 44 21 22 00 00 00"))

    def test_data_string_case_is_preserved(self):
        self.assertEqual(self.body('10 DATA "priwet",X\n'), bytes.fromhex(
            "12 08 0a 00 83 20 22 70 72 69 77 65 74 22 2c 58 00 00 00"))

    def test_unquoted_data_case_is_preserved(self):
        self.assertEqual(self.body('10 DATA aAzZ,"xX"\n'), bytes.fromhex(
            "11 08 0a 00 83 20 61 41 7a 5a 2c 22 78 58 22 00 00 00"))

    def test_rem_case_is_preserved(self):
        self.assertEqual(self.body('10 REM aAzZ "qQ"\n'), bytes.fromhex(
            "10 08 0a 00 b2 61 41 7a 5a 20 22 71 51 22 00 00 00"))

    def test_assembler_comment_case_is_preserved(self):
        self.assertEqual(self.body('10 !LDA#0;note ABC xyz\n'), bytes.fromhex(
            "19 08 0a 00 8e 4c 44 41 23 30 3b 6e 6f 74 65 20 41 42 43 20 78 79 7a 00 00 00"))

    def test_rem_and_data_verbatim_spacing(self):
        self.assertEqual(self.body("10 REM  A: B!C\n"),
            bytes.fromhex("0d 08 0a 00 b2 41 3a 20 42 21 43 00 00 00"))
        self.assertEqual(self.body('20 DATA  1, "A:B", X:PRINT "Y"\n'),
            bytes.fromhex("19 08 14 00 83 20 20 31 2c 20 22 41 3a 42 22 2c 20 58 3a ba 22 59 22 00 00 00"))

    def test_keyword_matching_is_greedy(self):
        data = tool.basic_tokenize("10 ORANGE=1:PRINTA=2:IFX=3\n")
        self.assertEqual(tool.basic_names(data), ["ANGE"])
        self.assertEqual(self.body("10 ORANGE=1:PRINTA=2:IFX=3\n"),
            bytes.fromhex("15 08 0a 00 ce 01 01 d0 31 3a ba 41 d0 32 3a ad 58 d0 33 00 00 00"
                " 41 4e 47 c5 00 04 00"))

    def test_long_name_rules(self):
        data = tool.basic_tokenize('10 A=1:B$="X":AB=2:A1=3:AB$="Y":A%=4\n')
        self.assertEqual(tool.basic_names(data), ["AB", "A1"])
        self.assertEqual(self.body('10 A=1:B$="X":AB=2:A1=3:AB$="Y":A%=4\n'), bytes.fromhex(
            "27 08 0a 00 41 d0 31 3a 42 24 d0 22 58 22 3a 01 01 d0 32 3a 01 02 d0 33 3a"
            " 01 01 24 d0 22 59 22 3a 41 25 d0 34 00 00 00 41 c2 41 b1 00 04 00"))

    def test_inline_asm_minimal_loop(self):
        source = "10 *$6000:\n20 !LOOP:LDA#0\n30 !BNELOOP\n40 !RTS\n50 !:\n60 END\n"
        data = tool.basic_tokenize(source)
        self.assertEqual(tool.basic_names(data), ["LOOP"])
        self.assertEqual(self.body(source), bytes.fromhex(
            "0d 08 0a 00 ca 24 36 30 30 30 3a 00"
            " 1b 08 14 00 8e 01 01 3a 4c 44 41 23 30 00"
            " 26 08 1e 00 8e 42 4e 45 01 01 00"
            " 2f 08 28 00 8e 52 54 53 00"
            " 36 08 32 00 8e 3a 00"
            " 3c 08 3c 00 80 00 00 00"
            " 4c 4f 4f d0 00 04 00"))

    def test_inline_asm_forward_and_backward_branches(self):
        body = self.body("10 !BEGIN:LDA#1!BEQDONE!BNEBEGIN\n20 !DONE:RTS\n30 !JSRSUB\n40 !SUB:RTS\n")
        self.assertIn(bytes.fromhex("8e 01 01 3a 4c 44 41 23 31 8e 42 45 51 01 02 8e 42 4e 45 01 01"), body)
        self.assertIn(bytes.fromhex("8e 01 02 3a 52 54 53"), body)
        self.assertIn(bytes.fromhex("8e 4a 53 52 01 03"), body)
        self.assertIn(bytes.fromhex("8e 01 03 3a 52 54 53"), body)

    def test_inline_asm_label_starting_with_mnemonic(self):
        # The ROM matches 6502 mnemonics greedily, so START splits as STA + RT.
        self.assertEqual(self.body("10 !START:LDA#1\n20 !BNELOOP\n"),
            bytes.fromhex("11 08 0a 00 8e 53 54 41 01 01 3a 01 02 23 31 00"
                " 1c 08 14 00 8e 42 4e 45 01 03 00 00 00"
                " 52 d4 4c 44 c1 4c 4f 4f d0 00 09 00"))

    def test_inline_asm_keyword_colliding_mnemonics(self):
        self.assertEqual(self.body("10 !AND#$0F!ORA#$80!EOR#1!ASL!LSR!ROL!ROR!BIT$20\n"),
            bytes.fromhex("33 08 0a 00 8e 41 4e 44 23 24 30 46 8e 4f 52 41 23 24 38 30"
                " 8e 45 4f 52 23 31 8e 41 53 4c 8e 4c 53 52 8e 52 4f 4c 8e 52 4f 52 8e 42 49 54 24 32 30 00 00 00"))

    def test_inline_asm_short_labels_and_indexed(self):
        self.assertEqual(self.body("10 !M:LDA$E0,X!STA$3100,X!INX!CPX#$20!BNEM\n"),
            bytes.fromhex("2d 08 0a 00 8e 4d 3a 4c 44 41 24 45 30 2c 58 8e 53 54 41 24 33 31 30 30 2c 58"
                " 8e 49 4e 58 8e 43 50 58 23 24 32 30 8e 42 4e 45 4d 00 00 00"))

    def test_inline_asm_expressions_in_operands(self):
        self.assertEqual(self.body("10 !STA$C089+PEEK($B7E9)!ADC#8-1!JMP(LOOP)\n20 !LOOP:RTS\n"),
            bytes.fromhex("28 08 0a 00 8e 53 54 41 24 43 30 38 39 c8 e2 28 24 42 37 45 39 29"
                " 8e 41 44 43 23 38 c9 31 8e 4a 4d 50 28 01 01 29 00"
                " 34 08 14 00 8e 01 01 3a 52 54 53 00 00 00"
                " 4c 4f 4f d0 00 04 00"))

    def test_inline_asm_literal_bytes_and_end(self):
        self.assertEqual(self.body("10 !$2C\n20 !:\n30 !LDA#0:!PRINT \"OK\"\n"),
            bytes.fromhex("0a 08 0a 00 8e 24 32 43 00"
                " 11 08 14 00 8e 3a 00"
                " 23 08 1e 00 8e 4c 44 41 23 30 3a 8e ba 22 4f 4b 22 00 00 00"))

    def test_inline_asm_semicolon_comment(self):
        data = tool.basic_tokenize("10 !LDA#0;NOTE!$2C\n")
        self.assertEqual(tool.basic_names(data), [])
        self.assertEqual(self.body("10 !LDA#0;NOTE!$2C\n"),
            bytes.fromhex("15 08 0a 00 8e 4c 44 41 23 30 3b 4e 4f 54 45 8e 24 32 43 00 00 00"))

    def test_listing_round_trip_preserves_bytes(self):
        source = ('10 A=1:LONGNAME=2:B$="HI"\n'
            '20 PRINT "HELLO";A+1;PEEK($C089)\n'
            '30 DATA  1,2,"HI":REM COMMENT\n'
            '40 *$6000:\n'
            '50 !LOOP:LDA#0\n'
            '60 !BNELOOP\n'
            '70 !WTFR:JSRFIN\n'
            '80 !STA$C089+PEEK($B7E9)\n'
            '90 !ADC#8-1\n'
            '100 !JMP(LOOP)\n'
            '110 !$2C\n'
            '120 !:\n'
            '130 END\n')
        once = tool.basic_tokenize(source)
        twice = tool.basic_tokenize(tool.basic_listing(once))
        self.assertEqual(twice, once)


class UnpackPackTest(ToolTest):
    """Images unpacked into folders and packed back."""

    def unpack(self, name, data, *options):
        """Unpack a file made of data; return the folder and what the tool printed."""
        source = self.make(name, data)
        status, output = self.run_tool("unpack", *options, source)
        self.assertEqual(status, 0, output)
        return source + ".files", output

    def packed(self, folder, target, *options):
        status, output = self.run_tool("pack", *options, folder, self.path(target))
        self.assertEqual(status, 0, output)
        return read(self.path(target)), output

    def test_every_format_packs_back(self):
        dsk = self.make("DISK.dsk", dos33_dsk())
        for image_format in ("dsk", "do", "po", "nic", "nib", "hfe"):
            image = (read(dsk) if image_format == "dsk"
                else self.converted(dsk, self.path("made.%s" % image_format)))
            folder, output = self.unpack("ONE.%s" % image_format, image)
            self.assertIn("packs back to the same image, byte for byte", output, image_format)
            packed, _ = self.packed(folder, "back.%s" % image_format)
            self.assertEqual(packed, image, image_format)

    def test_files_listing_and_json(self):
        folder, output = self.unpack("DISK.dsk", dos33_dsk())
        self.assertIn("DOS 3.3, release 3, volume 254: 1 file", output)
        self.assertEqual(read(os.path.join(folder, "files", "HELLO.A")), HELLO)
        self.assertEqual(read(os.path.join(folder, "files", "HELLO.A.txt")).decode("utf-8"),
            "10 PRINT \"HELLO FROM A MADE-UP DISK\"\n20 END\n")
        with open(os.path.join(folder, "disk.json"), encoding="utf-8") as stream:
            meta = json.load(stream)
        self.assertEqual(meta["file_system"], "dos33")
        self.assertEqual(meta["files"][0]["_name"], "HELLO")
        self.assertEqual(meta["files"][0]["catalog"], [17, 15, 0])
        self.assertTrue(os.path.exists(os.path.join(folder, "catalog.hex")))

    def test_changed_file_goes_into_its_sectors(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        changed = HELLO.replace(b"MADE-UP", b"CHANGED")
        write(os.path.join(folder, "files", "HELLO.A"), changed)
        packed, _ = self.packed(folder, "back.dsk")
        sector = dsk_sector(packed, 18, tool.DOS_ORDER.index(14))
        self.assertEqual(sector, (struct.pack("<H", len(changed)) + changed).ljust(256, b"\0"))

    def test_file_that_outgrows_its_sectors_allocates_more(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        write(os.path.join(folder, "files", "HELLO.A"), HELLO + bytes(300))
        packed, output = self.packed(folder, "back.dsk")
        self.assertIn("grew from 1 sector to 2 sectors", output)
        with open(os.path.join(folder, "disk.json"), encoding="utf-8") as stream:
            meta = json.load(stream)
        self.assertEqual(meta["files"][0]["_sectors"], 2)
        dos = tool.read_dos(packed, 35)
        entry = next(entry for entry in dos.entries if entry.where == (17, 15, 0))
        self.assertEqual(len(entry.positions), 2)
        self.assertFalse(dos.free(*entry.positions[-1]))
        with open(os.path.join(folder, "catalog.hex"), encoding="utf-8") as stream:
            catalog = stream.read()
        self.assertIn("a track/sector list of HELLO", catalog)

    def test_changed_listing_needs_tokenize(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        write(os.path.join(folder, "files", "HELLO.A.txt"), b"10 PRINT \"OTHER\"\n")
        status, output = self.run_tool("pack", folder, self.path("back.dsk"))
        self.assertEqual(status, 2)
        self.assertIn("use --tokenize to pack the text, or delete it", output)
        self.assertFalse(os.path.exists(self.path("back.dsk")))

    def test_tokenize_changed_listing(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        source = "10 PRINT \"OTHER\"\n20 END\n"
        expected = "10 PRINT \"OTHER\"\n20 END\n"
        write(os.path.join(folder, "files", "HELLO.A.txt"), source.encode("utf-8"))
        self.packed(folder, "back.dsk", "-t")
        body = read(os.path.join(folder, "files", "HELLO.A"))
        with open(os.path.join(folder, "disk.json"), encoding="utf-8") as stream:
            meta = json.load(stream)
        header = bytes.fromhex(meta["files"][0]["header"])
        self.assertEqual(tool.basic_listing(header + body), expected)
        self.assertEqual(meta["files"][0]["sha1"], tool.sha1(body))
        self.assertEqual(meta["files"][0]["listing"]["sha1"], tool.sha1(expected.encode("utf-8")))

    def test_tokenize_short_and_long_forms_are_identical(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        for dialect, source, forms in (
                ("agat7", "10 LONGNAME=1: PRINT LONGNAME\n",
                    (("-t",), ("--tokenize",), ("-t", "agat7"), ("--tokenize", "agat7"),
                        ("-tagat7",), ("--tokenize=agat7",))),
                ("apple2", "10 PRINT \"HI\"\n",
                    (("-t", "apple2"), ("--tokenize", "apple2"), ("-tapple2",),
                        ("--tokenize=apple2",)))):
            write(os.path.join(folder, "files", "HELLO.A.txt"), source.encode("ascii"))
            results = []
            for index, args in enumerate(forms):
                target = self.path("tok%d.dsk" % index)
                status, output = self.run_tool("pack", *args, folder, target)
                self.assertEqual(status, 0, output)
                results.append(read(target))
            target = self.path("tok-last.dsk")
            status, output = self.run_tool("pack", folder, target, *forms[0])
            self.assertEqual(status, 0, output)
            results.append(read(target))
            for image in results[1:]:
                self.assertEqual(image, results[0], forms[0])
            packed_folder, _ = self.unpack("CHECK-%s.dsk" % dialect, results[0])
            self.assertEqual(read(os.path.join(packed_folder, "files", "HELLO.A")),
                tool.basic_tokenize(source, dialect)[2:])

    def test_tokenize_case_and_long_names(self):
        source = "10 longname=1: print longname\n20 \u043f\u0440\u0438\u0432\u0435\u0442=\u0436\n"
        data = tool.basic_tokenize(source)
        self.assertEqual(tool.basic_listing(data),
            "10 LONGNAME=1: PRINT LONGNAME\n20 \u041f\u0420\u0418\u0412\u0415\u0422=\u0416\n")
        data = tool.basic_tokenize("10 ab=1: print ab\n", "apple2")
        self.assertEqual(tool.basic_listing(data), "10 AB=1: PRINT AB\n")

    def test_tokenize_hex_addresses(self):
        source = "10 A=PEEK($5FF0)+PEEK($c0b9)+PEEK($FF0)\n"
        data = tool.basic_tokenize(source)
        self.assertEqual(tool.basic_listing(data),
            "10 A= PEEK ($5FF0)+ PEEK ($C0B9)+ PEEK ($FF0)\n")

    def test_tokenize_bad_character_has_position(self):
        with self.assertRaises(tool.Failure) as caught:
            tool.basic_tokenize("10 PRINT " + chr(0x1F600) + "\n")
        message = str(caught.exception)
        self.assertIn("line 10, column 7", message)
        self.assertIn("U+1F600", message)

    def test_tokenize_growth_needs_free_sectors(self):
        folder, _ = self.unpack("DISK.dsk", dos33_dsk())
        write(os.path.join(folder, "files", "HELLO.A.txt"),
            ("10 PRINT \"" + "X" * 300 + "\"\n").encode("ascii"))
        image = bytearray(dos33_dsk())
        for track in range(35):
            at = tool.dos_offset(17, 0) + 0x38 + 4 * track
            image[at:at + 2] = b"\0\0"
        write(os.path.join(folder, "catalog.hex"), tool.catalog_dump(tool.read_dos(image, 35)))
        status, output = self.run_tool("pack", "-t", folder, self.path("back.dsk"))
        self.assertEqual(status, 2)
        self.assertIn("not enough free sectors", output)
        self.assertFalse(os.path.exists(self.path("back.dsk")))

    def test_label_goes_along(self):
        label = b"AGAT-DISK" + bytes(103) + b"NAME".ljust(16, b"\0")
        folder, output = self.unpack("LABEL.dsk", dos33_dsk() + label)
        self.assertIn("byte for byte", output)
        self.assertTrue(os.path.exists(os.path.join(folder, "label.hex")))
        packed, _ = self.packed(folder, "back.dsk")
        self.assertEqual(packed, dos33_dsk() + label)

    def test_disk_of_no_catalog_is_sectors(self):
        folder, output = self.unpack("DISK.dsk", made_up_dsk())
        self.assertIn("byte for byte", output)
        self.assertEqual(sorted(os.listdir(folder)), ["disk.json", "sectors.hex"])
        packed, _ = self.packed(folder, "back.dsk")
        self.assertEqual(packed, made_up_dsk())

    def test_catalog_name_with_type_suffix_is_not_doubled(self):
        image = bytearray(dos33_dsk())
        dos_put(image, 17, 0, 0x38 + 4 * 19, (0x3FFF).to_bytes(2, "big"))
        for index, (name, text) in enumerate((
                (b"README.T", b"FIRST\x8d\0"),
                (b"README", b"SECOND\x8d\0"))):
            list_sector, data_sector = 15 - 2 * index, 14 - 2 * index
            catalog_name = bytes(char | 0x80 for char in name).ljust(30, b"\xA0")
            dos_put(image, 17, 15, 0x0B + 35 * (index + 1),
                bytes([19, list_sector, 0x00]) + catalog_name + b"\x01\x00")
            dos_put(image, 19, list_sector, 0x0C, bytes([19, data_sector]))
            dos_put(image, 19, data_sector, 0, text)
        folder, _ = self.unpack("SUFFIX.dsk", bytes(image))
        self.assertEqual(read(os.path.join(folder, "files", "README.T")), b"FIRST\x8d")
        self.assertEqual(read(os.path.join(folder, "files", "README.T.txt")).decode("utf-8"),
            "first\n")
        self.assertEqual(read(os.path.join(folder, "files", "README~2.T")), b"SECOND\x8d")
        packed, _ = self.packed(folder, "back.dsk")
        self.assertEqual(packed, bytes(image))

    def test_agat_directory_and_cyrillic_names(self):
        folder, output = self.unpack("AGAT.dsk", agat_dos_dsk())
        self.assertIn("2 files in 2 directories", output)
        hare = os.path.join(folder, "files", tool.agat_text(GAMES), tool.agat_text(HARE) + ".T")
        self.assertEqual(read(hare), CARROT + b"\x8D")
        self.assertEqual(read(hare + ".txt").decode("utf-8"), tool.agat_text(CARROT) + "\n")
        packed, _ = self.packed(folder, "back.dsk")
        self.assertEqual(packed, agat_dos_dsk())

    def test_track_image_keeps_volumes_and_spare_pairs(self):
        disk = tool.read_image(dos33_dsk(), "dsk", "x")[0]
        disk = tool.SectorDisk([[sector._replace(volume=9, spare=(tool.swapped_low_bits(
            sector.data[0]), tool.swapped_low_bits(sector.data[1]))) for sector in sectors]
            for sectors in disk.sectors])
        nic = tool.nic_bytes(disk)
        folder, output = self.unpack("DOS.nic", nic)
        self.assertIn("byte for byte", output)
        with open(os.path.join(folder, "disk.json"), encoding="utf-8") as stream:
            meta = json.load(stream)
        self.assertEqual((meta["volume"], meta["spare_pairs"]), (9, "dos"))
        packed, _ = self.packed(folder, "back.nic")
        self.assertEqual(packed, nic)

    def test_unreadable_sectors_need_salvage(self):
        nic = bytearray(made_up_nic())
        nic[(18 * 16 + 3) * 512 + 100] ^= 0xFF  # a nibble of a data field
        source = self.make("BAD.nic", bytes(nic))
        status, output = self.run_tool("unpack", source)
        self.assertEqual(status, 2)
        self.assertIn("can't be unpacked without losing", output)
        folder, output = self.unpack("BAD2.nic", bytes(nic), "--salvage")
        with open(os.path.join(folder, "disk.json"), encoding="utf-8") as stream:
            self.assertEqual(json.load(stream)["_unreadable"], ["18:3"])

    def test_options_that_dont_fit_are_explained(self):
        source = self.make("DISK.dsk", dos33_dsk())
        for args, words in ((("unpack", "--volume", "5", source), "--volume can't be used"),
                (("unpack", "--rate", "250", source), "--rate can't be used"),
                (("unpack", "--salvage", source), "--salvage can't be used")):
            status, output = self.run_tool(*args)
            self.assertEqual(status, 2, args)
            self.assertIn(words, output)
        folder, _ = self.unpack("DISK2.dsk", dos33_dsk())
        for args, words in ((("pack", "--salvage", folder), "--salvage can't be used"),
                (("pack", "--rate", "250", folder, self.path("x.dsk")), "--rate can't be used")):
            status, output = self.run_tool(*args)
            self.assertEqual(status, 2, args)
            self.assertIn(words, output)

    def test_backups(self):
        source = self.make("DISK.dsk", dos33_dsk())
        for _ in range(2):
            status, output = self.run_tool("unpack", source)
            self.assertEqual(status, 0, output)
        self.assertTrue(os.path.isdir(source + ".files.BAK"))
        status, output = self.run_tool("unpack", source)
        self.assertEqual(status, 2)
        self.assertIn("move one of them away", output)


class InstallTest(ToolTest):

    def fake_registry(self):
        registry = mock.Mock()
        registry.HKEY_CURRENT_USER = object()
        registry.REG_SZ = 1
        registry.REG_EXPAND_SZ = 2
        keys = []
        for _ in tool.WIN_MENU_EXTENSIONS:
            key, command_key = mock.MagicMock(), mock.MagicMock()
            key.__enter__.return_value = key
            command_key.__enter__.return_value = command_key
            keys.extend((key, command_key))
        registry.CreateKey.side_effect = keys
        return registry, keys

    def test_install_writes_launchers_and_explorer_menu(self):
        registry, keys = self.fake_registry()
        with mock.patch.dict(sys.modules, {"winreg": registry}), mock.patch.object(
                tool.sys, "platform", "win32"):
            status, output = self.run_tool("install", self.directory)
        self.assertEqual(status, 0, output)
        shell_path = self.path(tool.LAUNCHER_NAME)
        batch_path = self.path(tool.LAUNCHER_NAME + ".cmd")
        with open(shell_path, "rb") as handle:
            shell = handle.read()
        self.assertNotIn(b"\r", shell)
        self.assertIn(sys.executable.encode(), shell)
        self.assertIn(os.path.abspath(tool.__file__).replace("\\", "/").encode(), shell)
        if os.name == "posix":
            self.assertTrue(os.stat(shell_path).st_mode & stat.S_IXUSR)
        with open(batch_path, "rb") as handle:
            batch = handle.read()
        self.assertTrue(batch.endswith(b"\r\n"))
        self.assertNotIn(b"\n", batch[:-2])
        self.assertIn(sys.executable.encode(), batch)
        self.assertIn(os.path.abspath(tool.__file__).encode(), batch)
        paths = [call.args[1] for call in registry.CreateKey.call_args_list]
        self.assertEqual(paths[::2],
            [tool.WIN_MENU_KEY % extension for extension in tool.WIN_MENU_EXTENSIONS])
        self.assertEqual(paths[1::2], ["command"] * len(tool.WIN_MENU_EXTENSIONS))
        values = registry.SetValueEx.call_args_list
        self.assertEqual(len(values), 2 * len(tool.WIN_MENU_EXTENSIONS))
        for index, extension in enumerate(tool.WIN_MENU_EXTENSIONS):
            self.assertEqual(values[2 * index].args[4], tool.WIN_MENU_TEXT)
            command = values[2 * index + 1].args[4]
            self.assertIn('unpack "%1" & pause', command)
            self.assertIn(os.path.abspath(tool.__file__), command)
            self.assertIn(extension, output)

    def test_install_removes_legacy_menu_and_launchers(self):
        registry, _ = self.fake_registry()
        legacy_keys = [mock.Mock() for _ in tool.WIN_MENU_EXTENSIONS]
        for key in legacy_keys:
            key.Close.return_value = None
        registry.OpenKey.side_effect = legacy_keys
        for name in ("apple2-disk-converter", "apple2-disk-converter.cmd"):
            write(self.path(name), b"old")
        with mock.patch.dict(sys.modules, {"winreg": registry}), mock.patch.object(
                tool.sys, "platform", "win32"):
            status, output = self.run_tool("install", self.directory)
        self.assertEqual(status, 0, output)
        deleted = [call.args[1] for call in registry.DeleteKey.call_args_list]
        expected = []
        for extension in tool.WIN_MENU_EXTENSIONS:
            expected.extend((tool.LEGACY_MENU_KEY % extension + r"\command",
                tool.LEGACY_MENU_KEY % extension))
        self.assertEqual(deleted, expected)
        self.assertFalse(os.path.exists(self.path("apple2-disk-converter")))
        self.assertFalse(os.path.exists(self.path("apple2-disk-converter.cmd")))
        self.assertIn("Removed the old", output)

    def test_install_dry_run_writes_nothing(self):
        registry, _ = self.fake_registry()
        with mock.patch.dict(sys.modules, {"winreg": registry}), mock.patch.object(
                tool.sys, "platform", "win32"):
            status, output = self.run_tool("install", self.directory, "--dry-run")
        self.assertEqual(status, 0, output)
        self.assertIn("Dry run", output)
        self.assertEqual(os.listdir(self.directory), [])
        registry.CreateKey.assert_not_called()

    def test_install_posix_skips_explorer_menu(self):
        with mock.patch.object(tool.sys, "platform", "linux"):
            status, output = self.run_tool("install", self.directory)
        self.assertEqual(status, 0, output)
        self.assertIn("only installed on Windows", output)
        self.assertTrue(os.path.isfile(self.path(tool.LAUNCHER_NAME + ".cmd")))

    def test_install_rejects_bad_arguments(self):
        for args in (("install",), ("install", self.directory, "extra"),
                ("install", self.path("missing"))):
            status, output = self.run_tool(*args)
            self.assertEqual(status, 2, args)
            self.assertIn("directory", output)


if __name__ == "__main__":
    unittest.main()
