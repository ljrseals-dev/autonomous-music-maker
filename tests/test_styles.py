import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import automusic, styles

USER = ("drone ambient, cinematic, vintage hardware, hazy, expansive "
        "hip hip style and yop design quality")


class StyleTests(unittest.TestCase):
    def test_typos_and_missing_commas(self):
        tags = styles.clean_tags(USER)
        self.assertIn("hip hop style", tags)
        self.assertIn("top design quality", tags)
        self.assertIn("expansive", tags)

    def test_parse(self):
        p = styles.parse_style(USER)
        self.assertEqual((p["drums"], p["bpm"], p["scale"], p["killer_preset"]),
                         ("boombap", 80, "minor", "Resonant Drone"))
        self.assertAlmostEqual(p["lead_scale"], 0.5)
        self.assertGreaterEqual(p["swing"], 0.4)
        self.assertEqual(styles.parse_style("ambient pad")["drums"], "sparse")
        self.assertEqual(styles.parse_style("uplifting house")["scale"], "major")

    def test_cli_style_applies_and_flags_override(self):
        c = automusic.main(["--style", USER, "-s", "3", "--form", "short", "-o", os.devnull])
        self.assertEqual((c.bpm, c.scale_name, c.drum_style), (80, "minor", "boombap"))
        c = automusic.main(["--style", USER, "--bpm", "95", "-s", "3", "--form", "short", "-o", os.devnull])
        self.assertEqual(c.bpm, 95)

    def test_style_changes_drums(self):
        def drum_notes(style):
            c = automusic.main(["--style", style, "-s", "3", "--form", "short", "-o", os.devnull])
            return len(c.compose()[4].notes)
        self.assertNotEqual(drum_notes("hip hop"), drum_notes("ambient"))


if __name__ == "__main__":
    unittest.main()
