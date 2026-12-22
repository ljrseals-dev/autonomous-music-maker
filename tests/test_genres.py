import os, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "contrib", "sardine-killer"))
import automusic, genres, heart_bridge
from killer_presets import PRESETS

NO_DRUMS = {25, 41, 50, 51, 56}  # bluegrass, ambient, classical, new age, cinematic


class CatalogTests(unittest.TestCase):
    def test_56_valid_entries(self):
        self.assertEqual([g.n for g in genres.GENRES], list(range(1, 57)))
        for g in genres.GENRES:
            self.assertIn(g.mode, automusic.SCALES)
            self.assertIn(g.form, (*automusic.FORMS, "adaptive"))
            self.assertIn(g.preset, PRESETS)
            self.assertTrue(g.drums in automusic.DRUM_PATTERNS or g.drums in ("four", "none"), g.name)
            self.assertTrue(all(0 <= p <= 127 for p in g.progs))
            self.assertLessEqual(g.bpm[0], g.bpm[1])
            self.assertEqual(len(g.refs), 3)

    def test_find(self):
        self.assertEqual(genres.find("trap").n, 17)
        self.assertEqual(genres.find(17).name, "Trap")
        self.assertEqual(genres.find("hip hop").n, 16)
        self.assertEqual(genres.find("R&B").n, 15)
        self.assertEqual(genres.find("drum and bass").n, 39)
        self.assertIsNone(genres.find("polka metal fusion"))
        self.assertEqual(genres.find("57"), None)

    def test_settings_deterministic_and_in_range(self):
        for g in genres.GENRES:
            a, b = genres.settings(g, 3), genres.settings(g, 3)
            self.assertEqual(a, b)
            self.assertTrue(g.bpm[0] <= a["bpm"] <= g.bpm[1])

    def test_all_genres_compose_valid_midi(self):
        for g in genres.GENRES:
            p = tempfile.mktemp(suffix=".mid")
            c = automusic.main(["--genre", str(g.n), "-s", "1", "--form", "short", "-o", p])
            with open(p, "rb") as f:
                self.assertEqual(f.read(4), b"MThd")
            os.unlink(p)
            drums = len(c.tracks[4].notes)
            (self.assertEqual if g.n in NO_DRUMS else self.assertGreater)(drums, 0 if g.n in NO_DRUMS else 0, g.name)

    def test_genre_programs_applied(self):
        c = automusic.main(["--genre", "gospel", "-s", "1", "--form", "short", "-o", os.devnull])
        self.assertEqual(c.programs, (52, 33, 16))

    def test_groove_differs_by_genre(self):
        def snare_steps(name):
            c = automusic.main(["--genre", name, "-s", "2", "--form", "short", "-o", os.devnull])
            return sorted({round((t % automusic.BAR) / automusic.SIXTEENTH) % 16
                           for t, d, p, v in c.tracks[4].notes if p == 38})
        self.assertEqual(snare_steps("trap")[:1], [8])  # half-time snare on beat 3
        self.assertIn(4, snare_steps("punk rock"))


class HeartBridgeTests(unittest.TestCase):
    def test_prompt_rules(self):
        for g in genres.GENRES:
            c = automusic.main(["--genre", str(g.n), "-s", "4", "--form", "short", "-o", os.devnull])
            c.tracks  # composed
            pr = heart_bridge.genre_prompt(g, c, PRESETS[g.preset], 4)
            tags = pr["style"].split(", ")
            self.assertEqual(sum(t.endswith(" BPM") for t in tags), 1, g.name)
            self.assertNotIn("/", pr["title"])
            self.assertFalse(any(a.lower() in pr["style"].lower() for a in g.refs), g.name)
            self.assertNotIn("no drums" if g.n not in NO_DRUMS else "zzz", tags)
            self.assertEqual(set(pr["senses"]), {"sight", "hearing", "taste", "smell", "touch"})

    def test_genre_heart_end_to_end_with_file_generator(self):
        from sardine_bridge import FilePromptGenerator
        d = tempfile.mkdtemp()
        h = heart_bridge.GenreHeart(d)
        h.generators.append(FilePromptGenerator(os.path.join(d, "queue")))
        r = h.create_genre("Hip-Hop / Rap", seed=5, form="short", render=False)
        self.assertTrue(os.path.exists(r["midi"]))
        self.assertTrue(os.path.exists(os.path.join(d, "hip-hop-rap.genre.json")))
        self.assertEqual(len(r["generator_results"]), 1)
        self.assertTrue(os.path.exists(r["generator_results"][0]))

    def test_unknown_genre(self):
        with self.assertRaises(ValueError):
            heart_bridge.GenreHeart(tempfile.mkdtemp()).create_genre("nonsense")


if __name__ == "__main__":
    unittest.main()
