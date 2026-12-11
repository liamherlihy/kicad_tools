from math import sqrt
import unittest

from plugins.kicad_tools.via_impedance.model import Copper, Via
from plugins.kicad_tools.via_impedance.plane_geometry import filled_plane_holes, measure_antipads


STACKUP = tuple(Copper(i, f"L{i}", 35_000) for i in range(1, 5))
OUTLINE = [(-2_000_000, -2_000_000), (3_000_000, -2_000_000),
           (3_000_000, 2_000_000), (-2_000_000, 2_000_000)]
FIRST = Via("a", 0, 0, "P", 200_000, 400_000, 1, 4)
SECOND = Via("b", 1_000_000, 0, "N", 200_000, 400_000, 1, 4)


def rectangle(left, bottom, right, top):
    return [(left, bottom), (right, bottom), (right, top), (left, top)]


class PlaneGeometryTests(unittest.TestCase):
    def test_fractured_ki_cad_ring_retains_its_clearance_hole(self):
        hole = rectangle(-250_000, -250_000, 250_000, 250_000)
        fractured = [OUTLINE[0], *hole, hole[0], *OUTLINE]
        plane_holes = filled_plane_holes([(2, "VCC", fractured, []), (3, "GND", OUTLINE, [hole])])
        openings = measure_antipads(plane_holes, STACKUP, [FIRST], [1, 4], [2, 3])
        first, second = openings
        self.assertEqual(first.diameters_mm, second.diameters_mm)
        self.assertGreater(first.diameters_mm[0], 0.5)
        self.assertLess(first.diameters_mm[0], 0.5 * sqrt(2))

    def test_shared_and_separate_openings_can_differ_by_layer(self):
        left = rectangle(-250_000, -250_000, 250_000, 250_000)
        right = rectangle(700_000, -300_000, 1_300_000, 300_000)
        shared = rectangle(-300_000, -400_000, 1_300_000, 400_000)
        plane_holes = filled_plane_holes([(2, "VCC", OUTLINE, [left, right]), (3, "GND", OUTLINE, [shared])])
        separate, common = measure_antipads(plane_holes, STACKUP, [SECOND, FIRST], [1, 4], [2, 3], include_profile=True)
        self.assertGreater(separate.diameters_mm[1], separate.diameters_mm[0])
        self.assertGreater(separate.diameters_mm[1], 0.6)
        self.assertAlmostEqual(common.width_mm, 0.8)
        self.assertAlmostEqual(common.length_mm, 1.6)
        self.assertEqual(separate.profile_gaps_mm, ((-0.25, 0.25), (0.7, 1.3)))
        self.assertEqual(common.profile_gaps_mm, ((-0.3, 1.3),))

    def test_single_via_profile_preserves_off_center_plane_gap(self):
        hole = rectangle(-250_000, -300_000, 450_000, 300_000)
        plane = filled_plane_holes([(2, "VCC", OUTLINE, [hole])])
        opening, = measure_antipads(plane, STACKUP, [FIRST], [1, 4], [2, 2], include_profile=True)
        self.assertEqual(opening.profile_gaps_mm, ((-0.25, 0.45),))

    def test_missing_reference_opening_is_reported(self):
        hole = rectangle(-250_000, -250_000, 250_000, 250_000)
        plane_holes = filled_plane_holes([(2, "VCC", OUTLINE, [hole])])
        with self.assertRaisesRegex(ValueError, "No filled plane on L3"):
            measure_antipads(plane_holes, STACKUP, [FIRST], [1, 4], [2, 3])

    def test_a_distant_extension_does_not_dominate_the_equivalent_diameter(self):
        plane = rectangle(-2_000_000, -2_000_000, 30_000_000, 2_000_000)
        slot = rectangle(-300_000, -300_000, 20_000_000, 300_000)
        plane_holes = filled_plane_holes([(2, "VCC", plane, [slot])])
        opening, = measure_antipads(plane_holes, STACKUP, [FIRST], [1, 4], [2, 2])
        self.assertGreater(opening.diameters_mm[0], 0.6)
        self.assertLess(opening.diameters_mm[0], 1.2)
