import filecmp, os, sys, tempfile, unittest, wave
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import numpy as np
import automusic, heart, killer_render
from killer_presets import PRESETS


class KillerTests(unittest.TestCase):
    def test_contrib_killer128_synth_matches_top_level(self):
        self.assertTrue(filecmp.cmp(os.path.join(ROOT, "killer_synth.py"),
                                    os.path.join(ROOT, "contrib", "killer-128", "killer_synth.py"), shallow=False))

    def test_classifier_on_presets(self):
        chars = {n: heart.classify(p).character for n, p in PRESETS.items()}
        self.assertEqual(chars["Killer Bass"], "bass")
        self.assertEqual(chars["Resonant Drone"], "drone")  # DRONE rule reachable

    def test_render_tracks_small(self):
        tr = [automusic.Track("Bass", 2, 38), automusic.Track("Drums", 9)]
        tr[0].note(0, 480, 40, 100)
        tr[0].note(960, 480, 47, 100)
        tr[1].note(0, 240, 36, 110)
        tr[1].note(480, 240, 42, 70)
        a = killer_render.render_tracks(tr, 120)
        self.assertEqual(a.shape[1], 2)
        self.assertFalse(np.isnan(a).any())
        self.assertGreater(float(np.abs(a).max()), 0.05)
        self.assertLessEqual(float(np.abs(a).max()), 0.9)
        p = tempfile.mktemp(suffix=".wav")
        killer_render.write_wav(p, tr, 120)
        with wave.open(p) as w:
            self.assertEqual(w.getnchannels(), 2)
        os.unlink(p)

    def test_song_prompt_uses_real_tempo_and_key(self):
        c = automusic.Composer(42, "minor", 97, 53, "short")
        c.compose()
        pr = killer_render.song_prompt(c, "Killer Bass")
        self.assertIn("97 BPM", pr["style"])
        self.assertIn("F minor", pr["style"])
        self.assertEqual(sum(1 for t in pr["style"].split(", ") if t.endswith(" BPM")), 1)
        self.assertEqual(pr["song"]["bars"], 12)
        base = tempfile.mktemp()
        killer_render.write_prompt(base, pr)
        self.assertTrue(os.path.exists(base + ".prompt.json"))
        os.unlink(base + ".prompt.json"); os.unlink(base + ".prompt.txt")


if __name__ == "__main__":
    unittest.main()
