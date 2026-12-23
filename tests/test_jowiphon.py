import math, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
import jowiphon


class JowiphonTests(unittest.TestCase):
    def tone(self, db, sr=44100, secs=4):
        t = np.arange(sr * secs) / sr
        return np.stack([np.sin(2 * np.pi * 997 * t)] * 2, 1) * 10 ** (db / 20)

    def test_bs1770_reference_tone(self):  # 997 Hz stereo sine at -20 dBFS is -20 LUFS
        self.assertAlmostEqual(jowiphon.integrated_lufs(self.tone(-20), 44100), -20.0, delta=0.1)

    def test_law_and_ceiling(self):
        y, rep = jowiphon.process(self.tone(-6), 44100)
        self.assertAlmostEqual(rep["output_lufs"], -24.0, delta=0.1)
        self.assertLessEqual(rep["output_peak_dbfs"], -0.5)

    def test_void_gate_leaves_silence_alone(self):
        y, rep = jowiphon.process(self.tone(-90), 44100)
        self.assertTrue(rep["void_gated"])

    def test_noise_bed_shape(self):
        n = jowiphon.noise_bed(1 << 16, 44100, seed=1)
        F = np.abs(np.fft.rfft(n[:, 0])) ** 2; f = np.fft.rfftfreq(len(n), 1 / 44100)
        self.assertGreater(F[(f > 20) & (f < 60)].mean(), 3 * F[(f > 2000) & (f < 6000)].mean())


if __name__ == "__main__":
    unittest.main()
