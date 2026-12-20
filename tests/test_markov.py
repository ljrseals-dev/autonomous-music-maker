import math, os, random, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import markov


class MarkovTests(unittest.TestCase):
    def test_rows_sum_to_one(self):
        for c in (markov.melodic_chain(), markov.rhythmic_chain(), markov.diatonic_chain()):
            for row in c.rows:
                self.assertAlmostEqual(sum(row), 1.0, places=9)

    def test_determinism(self):
        w = lambda s: markov.melodic_chain(random.Random(s)).walk("I", 1000)
        self.assertEqual(w(0), w(0))
        self.assertNotEqual(w(0), w(1))

    def test_one_draw_per_step(self):
        rng = random.Random(5)
        c = markov.melodic_chain(rng)
        c.walk("I", 10)
        ref = random.Random(5)
        for _ in range(10):
            ref.random()
        self.assertEqual(rng.random(), ref.random())

    def test_stationary_and_entropy(self):
        c = markov.diatonic_chain()
        pi = c.stationary()
        nxt = [sum(pi[i] * c.rows[i][j] for i in range(c.n)) for j in range(c.n)]
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(pi, nxt)))
        self.assertTrue(0.0 <= c.entropy() <= math.log2(c.n))
        self.assertAlmostEqual(c["V"]["I"], 0.5, places=6)  # (8,1,1,1,1,3,1)/16

    def test_degenerate_row_uniform(self):
        c = markov.MarkovChain.from_weights(("a", "b"), ((0, 0), (1, 1)))
        self.assertEqual(c.rows[0], (0.5, 0.5))

    def test_roundtrip_with_tuple_states(self):
        c = markov.MarkovChain.from_weights(((0, 4, 7), (2, 5, 9)), ((2, 6), (3, 2)))
        p = tempfile.mktemp(suffix=".json")
        c.save(p)
        r = markov.MarkovChain.load(p)
        os.unlink(p)
        self.assertEqual(r.states, c.states)
        self.assertEqual(r.rows, c.rows)

    def test_higher_order(self):
        seq = ["I", "IV", "V", "I", "vi", "IV", "V", "I"]
        k2 = markov.HigherOrderMarkov.from_sequence(seq, 2, random.Random(0), smoothing=0.1)
        w = k2.walk(("I", "IV"), 12)
        self.assertEqual(len(w), 14)
        self.assertTrue(set(w) <= set(seq))

    def test_cadence_chooser_sections(self):
        for kind in markov.CADENCE_WEIGHTS:
            ch = markov.cadence_chooser(kind, random.Random(0))
            self.assertAlmostEqual(sum(ch.probabilities), 1.0)
        out = set(markov.cadence_chooser("outro", random.Random(0)).sample(200))
        self.assertIn("I", out)


if __name__ == "__main__":
    unittest.main()
