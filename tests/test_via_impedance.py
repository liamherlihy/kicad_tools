from dataclasses import replace
import json
from math import log, sqrt
from pathlib import Path
import sqlite3
import tempfile
import unittest

from plugins.kicad_tools.via_impedance import history
from plugins.kicad_tools.via_impedance.model import Antipad, Copper, Dielectric, Via, estimate, stale_reasons
from plugins.kicad_tools.via_impedance.profile_data import build_profile


STACKUP = (
    Copper(1, "F.Cu", 35_000),
    Copper(2, "In1.Cu", 35_000, (Dielectric(200_000, 4.0),)),
    Copper(3, "In2.Cu", 35_000, (Dielectric(900_000, 4.0),)),
    Copper(4, "B.Cu", 35_000, (Dielectric(200_000, 4.0),)),
)
VIA = Via("via-a", 0, 0, "P", 250_000, 500_000, 1, 4)
ANTIPADS = (Antipad(2, "VCC", (0.8,)), Antipad(3, "GND", (0.8,)))


class ViaImpedanceTests(unittest.TestCase):
    def test_manifest_uses_kicads_runtime_identifier_format(self):
        manifest = Path(__file__).resolve().parents[1] / "plugins" / "kicad_tools" / "plugin.json"
        identifier = json.loads(manifest.read_text(encoding="utf-8"))["identifier"]
        # KiCad's runtime applies a stricter reverse-DNS check than its JSON schema.
        self.assertRegex(identifier, r"^[a-zA-Z]{2,}(\.[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?){2,}$")

    def test_coax_reference_and_internal_layer_stub(self):
        record = estimate(STACKUP, [VIA], [1, 3], [2, 4], 0.8)
        self.assertAlmostEqual(record["per_via_ohms"], 34.894524294170424)
        self.assertAlmostEqual(record["signal_length_mm"], 1.17)
        self.assertEqual(record["stub_lengths_mm"], [0.0, 0.235])

    def test_symmetric_pair_reference(self):
        first = replace(VIA, drill_nm=300_000)
        second = replace(first, uuid="via-b", net="N", x_nm=750_000)
        record = estimate(STACKUP, [second, first], [1, 4], [2, 3], 0.7, 1.5)
        self.assertEqual([via["uuid"] for via in record["vias"]], ["via-a", "via-b"])
        self.assertAlmostEqual(record["differential_ohms"], 85.60710319434659)
        self.assertAlmostEqual(record["per_via_ohms"], 42.8035515971733)
        with self.assertRaisesRegex(ValueError, "span both pads"):
            estimate(STACKUP, [second, first], [1, 4], [2, 3], 0.7, 1.2)

    def test_stale_when_either_pair_member_moves_or_stackup_changes(self):
        second = replace(VIA, uuid="via-b", net="N", x_nm=750_000)
        pair_openings = (Antipad(2, "VCC", (0.7, 0.7)), Antipad(3, "GND", width_mm=0.7, length_mm=1.5))
        record = estimate(STACKUP, [VIA, second], [1, 4], [2, 3], antipads=pair_openings)
        self.assertEqual(stale_reasons(record, {VIA.uuid: VIA, second.uuid: second}, STACKUP), [])
        moved = replace(second, x_nm=800_000)
        changed = (*STACKUP[:3], replace(STACKUP[-1], thickness_nm=38_000))
        self.assertEqual(stale_reasons(record, {VIA.uuid: VIA, second.uuid: moved}, changed),
                         ["stackup changed", "N via moved"])
        self.assertEqual(stale_reasons(record, {VIA.uuid: VIA}, STACKUP), ["N via missing"])

    def test_unequal_plane_openings_are_weighted_individually(self):
        openings = (Antipad(2, "VCC", (0.65,)), Antipad(3, "GND", (0.9,)))
        record = estimate(STACKUP, [VIA], [1, 4], [2, 3], antipads=openings)
        expected = 30 * sqrt(log(0.65 / 0.25) * log(0.9 / 0.25))
        self.assertAlmostEqual(record["per_via_ohms"], expected)
        self.assertEqual([item["diameters_mm"] for item in record["plane_antipads"]], [[0.65], [0.9]])
        self.assertEqual(stale_reasons(record, {VIA.uuid: VIA}, STACKUP, ANTIPADS), ["plane antipads changed"])
        reverse = estimate(STACKUP, [VIA], [4, 1], [3, 2], antipads=openings)
        self.assertAlmostEqual(reverse["per_via_ohms"], expected)

    def test_manual_records_need_recalculation_with_measured_openings(self):
        record = estimate(STACKUP, [VIA], [1, 4], [2, 3], 0.8)
        self.assertEqual(stale_reasons(record, {VIA.uuid: VIA}, STACKUP), ["impedance model changed"])

    def test_profile_uses_physical_depths_and_selected_signal_direction(self):
        via = replace(VIA, land_mode="ends-and-connected")
        openings = (replace(ANTIPADS[0], profile_gaps_mm=((-0.25, 0.50),)), ANTIPADS[1])
        record = estimate(STACKUP, [via], [4, 2], [3, 1], antipads=(
            *openings, Antipad(1, "REF", (0.8,))))
        profile = build_profile(STACKUP, record)
        self.assertEqual([layer.signal_role for layer in profile.layers], ["", "Signal exit", "", "Signal entry"])
        self.assertEqual([layer.land_indexes for layer in profile.layers], [(0,), (0,), (), (0,)])
        self.assertEqual(profile.layers[1].gaps_mm, ((-0.25, 0.50),))
        self.assertAlmostEqual(profile.vias[0].top_mm, 0.0)
        self.assertAlmostEqual(profile.vias[0].bottom_mm, 1.44)
        self.assertAlmostEqual(profile.board_thickness_mm, 1.44)
        self.assertEqual(stale_reasons(record, {via.uuid: via}, STACKUP, (
            *ANTIPADS, Antipad(1, "REF", (0.8,)))), [])

    def test_history_preserves_old_calculations_and_reads_latest(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Board.via-impedance.sqlite3"
            self.assertEqual(history.latest(path), [])
            record = estimate(STACKUP, [VIA], [1, 4], [2, 3], antipads=ANTIPADS)
            history.append(path, record)
            self.assertEqual(history.latest(path), [record])
            moved = replace(VIA, x_nm=1)
            updated = estimate(STACKUP, [moved], [1, 4], [2, 3], antipads=ANTIPADS)
            history.append(path, updated)
            self.assertEqual(history.latest(path), [updated])
            self.assertEqual(stale_reasons(history.latest(path)[0], {moved.uuid: moved}, STACKUP), [])
            connection = sqlite3.connect(path)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0], 2)
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
