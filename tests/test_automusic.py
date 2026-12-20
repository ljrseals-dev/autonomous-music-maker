import os, struct, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import automusic


def parse(path):
    d = open(path, "rb").read()
    assert d[:4] == b"MThd"
    fmt, n, ppq = struct.unpack(">HHH", d[8:14])
    i, tracks = 14, []
    while i < len(d):
        assert d[i:i + 4] == b"MTrk"
        ln = struct.unpack(">I", d[i + 4:i + 8])[0]
        tracks.append(d[i + 8:i + 8 + ln])
        i += 8 + ln
    return fmt, n, ppq, tracks


def notes(body):
    """Return (on, off) counts and pitch list via a minimal event walker."""
    i, on, off, pitches, status = 0, 0, 0, [], 0
    while i < len(body):
        while body[i] & 0x80:
            i += 1
        i += 1
        b = body[i]
        if b == 0xFF:
            ln = body[i + 2]
            i += 3 + ln
            continue
        if b & 0x80:
            status, i = b, i + 1
        t = status & 0xF0
        if t == 0x90:
            on += 1
            pitches.append(body[i])
            i += 2
        elif t == 0x80:
            off += 1
            i += 2
        elif t == 0xC0:
            i += 1
    return on, off, pitches


class GenTests(unittest.TestCase):
    def gen(self, *args):
        p = tempfile.mktemp(suffix=".mid")
        automusic.main([*args, "-o", p])
        return p

    def test_valid_balanced_midi(self):
        p = self.gen("-s", "7")
        fmt, n, ppq, tracks = parse(p)
        self.assertEqual((fmt, n, ppq), (1, 5, 960))
        for t in tracks[1:]:
            on, off, pitches = notes(t)
            self.assertGreater(on, 0)
            self.assertEqual(on, off)
            self.assertTrue(all(0 <= x <= 127 for x in pitches))
        os.unlink(p)

    def test_seed_reproducible(self):
        a, b, c = self.gen("-s", "3"), self.gen("-s", "3"), self.gen("-s", "4")
        self.assertEqual(open(a, "rb").read(), open(b, "rb").read())
        self.assertNotEqual(open(a, "rb").read(), open(c, "rb").read())
        for p in (a, b, c):
            os.unlink(p)

    def test_every_scale_and_form(self):
        for sc in automusic.SCALES:
            for form in automusic.FORMS:
                p = self.gen("-s", "1", "--scale", sc, "--form", form)
                parse(p)
                os.unlink(p)

    def test_song_ends_on_tonic(self):
        c = automusic.main(["-s", "11", "-o", os.devnull])
        self.assertEqual(c.log[-1][2], "I")


if __name__ == "__main__":
    unittest.main()
