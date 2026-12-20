import filecmp, os, random, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import endless_engine, example_song, gm_helpers


class ModuleTests(unittest.TestCase):
    def test_contrib_copies_match_integrated_modules(self):
        for f in ("invisible_power.py", "section_clock.py"):
            self.assertTrue(filecmp.cmp(os.path.join(ROOT, f),
                                        os.path.join(ROOT, "contrib", "jim-hill-softmod", f), shallow=False))

    def test_all_jim_hill_files_present(self):
        have = set(os.listdir(os.path.join(ROOT, "contrib", "jim-hill-softmod")))
        self.assertTrue({"audio_renderer.py", "invisible_power.py", "section_clock.py",
                         "validate_goldfish.py", "README.md", "LICENSE", "image.jpg"} <= have)

    def test_gm_helpers_basics(self):
        self.assertAlmostEqual(gm_helpers.midi_to_hz(69), 440.0)
        self.assertEqual(gm_helpers.euclidean_rhythm(3, 8), [1, 0, 0, 1, 0, 0, 1, 0])
        out = gm_helpers.voice_lead([60, 64, 67], gm_helpers.pc_set(5, 9, 0), 55, 79)
        self.assertEqual(sorted(p % 12 for p in out), [0, 5, 9])

    def test_endless_example_renders_with_arp(self):
        p = tempfile.mktemp(suffix=".mid")
        example_song.main(p, seed=0)
        self.assertGreater(os.path.getsize(p), 1000)
        os.unlink(p)
        tracks = example_song.Arranger(seed=0).render_song()
        self.assertGreater(len(tracks["arp"]), 0)

    def test_drum_aliases(self):
        self.assertEqual(example_song._canon("Hook2"), "chorus")
        self.assertEqual(example_song._canon("Build1"), "prechorus")


if __name__ == "__main__":
    unittest.main()
