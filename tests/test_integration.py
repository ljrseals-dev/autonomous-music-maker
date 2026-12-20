import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import automusic
import invisible_power as ip
from section_clock import SectionClock


class IntegrationTests(unittest.TestCase):
    def test_d12_group_laws(self):
        G = ip.D12Orbit.group_elements()
        self.assertEqual(len(G), 24)
        for g in G:
            self.assertEqual(ip.D12Orbit.compose(g, ip.D12Orbit.inverse(g)), ip.D12Orbit.identity())
            for p in range(12):
                for h in G[:6]:
                    lhs = ip.D12Orbit.apply(ip.D12Orbit.apply(p, *h), *g)
                    k, r = ip.D12Orbit.compose(g, h)
                    self.assertEqual(lhs, ip.D12Orbit.apply(p, k, r))

    def test_golden_interpolant(self):
        self.assertAlmostEqual(ip.GoldenContour.normalized_interpolation(0), 0.0)
        self.assertAlmostEqual(ip.GoldenContour.normalized_interpolation(1), 1.0)

    def test_hook_in_scale_and_inversion_in_scale(self):
        for sc, offs in automusic.SCALES.items():
            c = automusic.Composer(5, sc, 100, 50, "short")
            self.assertTrue(all(p in offs for p in c.hook))
            inv = [ip.D12Orbit.quantize(ip.D12Orbit.reflection(p, 0), offs) for p in c.hook]
            self.assertTrue(all(p in offs for p in inv))

    def test_adaptive_form_energy_ordering(self):
        form = automusic.adaptive_form(100)
        self.assertEqual([k for k, _ in form], automusic.ADAPTIVE_ORDER)
        self.assertTrue(all(n % 2 == 0 and n >= 2 for _, n in form))
        d = dict(form)
        self.assertGreaterEqual(d["intro"], d["chorus"])  # low energy -> longer

    def test_hook_changes_output_and_seed_still_reproducible(self):
        def gen(*a):
            p = tempfile.mktemp(suffix=".mid")
            automusic.main([*a, "-o", p])
            with open(p, "rb") as f:
                data = f.read()
            os.unlink(p)
            return data
        a = gen("-s", "9", "--form", "adaptive")
        self.assertEqual(a, gen("-s", "9", "--form", "adaptive"))
        self.assertNotEqual(a, gen("-s", "9", "--form", "adaptive", "--no-hook"))

    def test_section_clock_never_skips(self):
        c = SectionClock(base_duration=4.0)
        c.advance(100.0, 0.5, 8)
        self.assertGreater(c.transitions, 10)


if __name__ == "__main__":
    unittest.main()
