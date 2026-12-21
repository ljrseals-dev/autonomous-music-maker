# autonomous-music-maker

Pure-Python autonomous composer built from the Seals generative-music stack:
**Markov** + **GM Helpers** + **Endless Engine** + the **Jim Hill / Goldfish
SoftMod** modules + the **Killer synth** and its preset-to-prompt heart. Writes
multi-track Standard MIDI Files that SunVox, any DAW or any player can open,
can render them to WAV with the Killer synth, and can write a Suno/Udio prompt.
MIDI needs no dependencies (Python 3.9+); `--render`/`--prompt` need numpy and scipy.

```
python3 automusic.py                         # random 52-bar song -> song.mid
python3 automusic.py -s 42 --form adaptive   # section lengths from SectionClock
python3 automusic.py --scale dorian --swing 0.5 --chords --analyze
python3 automusic.py -s 42 --render --prompt   # also song.wav + song.prompt.json/.txt
python3 automusic.py --style "drone ambient, cinematic, hip hop, hazy" --prompt
python3 example_song.py out.mid              # Endless Engine five-track song
python3 -m unittest discover -s tests
```

Flags: `-o`, `-s` seed, `--form short|song|adaptive`, `--bpm`,
`--scale major|minor|dorian|mixolydian`, `--root`, `--swing 0..1`,
`--no-hook`, `--chords`, `--analyze`, `--render`, `--prompt [PRESET]`, `--style "tags"`.

`--style` (see `styles.py`) maps Suno-style tags to settings: hip hop -> 88 BPM,
swing 0.4, boom-bap drums, minor; drone/ambient/hazy -> slower, sparser lead;
cinematic/dark -> minor; uplifting -> major. Explicit flags (`--bpm`, `--scale`,
`--swing`) override it. Your tags also lead the `--prompt` style line, with
common typos fixed ("hip hip" -> "hip hop").

## What is where

| File | Origin | Role |
|------|--------|------|
| `automusic.py` | new | the composer; ties everything below together |
| `markov.py` | Markov repo | chains: diatonic harmony, melodic, rhythmic, cadence choosers |
| `gm_helpers.py` | GM Helpers repo | `voice_lead` (pads), `euclidean_rhythm` (verse hats), `swing_offset`, `seeded_rng` |
| `invisible_power.py` | Jim Hill | `D12Orbit` motif hook (bridge = D12 reflection), `GoldenContour` dynamics |
| `section_clock.py` | Jim Hill | `--form adaptive` section lengths |
| `killer_synth.py`, `killer_presets.py` | killer-128 | the Killer synth (16x16 pin matrix, SVF, reverb, Killer Mode; PolyBLEP oscillators) |
| `heart.py` | sardine_killer | classifier + vocabulary banks -> Suno/Udio prompt |
| `killer_render.py` | new | renders the composed tracks through Killer presets (pads = Drift Pad, bass = Killer Bass, lead = Novelty Lead, drums = Kick/Noise Perc) and builds the song prompt with the real tempo, key and form |
| `endless_engine.py`, `example_song.py` | Endless Engine repo | infinite engine + five-track arranger, runnable on its own |
| `contrib/jim-hill-softmod/` | Jim Hill | the complete upload, untouched (incl. `audio_renderer.py`, `validate_goldfish.py`, image) |
| `contrib/killer-128/` | killer-128-complete.zip | the full 128-engine preset pipeline (schemas, adapters, library, embedder, CLIs), untouched |
| `contrib/sardine-killer/` | sardine_killer.zip | Sardine live-coding bridge + AI-generator adapters, untouched (its `out/` demo renders were dropped; `python demo.py` recreates them) |
| `docs/` | all repos + paper | READMEs, Technical Manuals, Chris Johnson's preset-to-prompt paper (`docs/killer/`) |

## How automusic.py composes

Harmony is a Markov walk with a cadence chooser at phrase ends (verse leans V,
chorus resolves I, bridge stays open, outro ends I). Melody degrees and note
lengths come from the melodic and rhythmic chains, snapping to chord tones on
strong beats. Pads are voice-led with minimal motion. Chorus phrases open with
a D12 orbit hook; the bridge plays its inversion. Golden-angle contour shapes
dynamics, with a golden-ratio build in the intro and fade in the outro. Every
component draws from its own RNG derived from the master seed, so a seed
reproduces the exact file.

## Notes on the supplied sources

* The uploaded `.py` files for Markov, Endless Engine, GM Helpers and the song
  example were Markdown exports with the code inside fenced blocks. The code
  blocks were extracted verbatim; the prose lives in `docs/`.
* `example_song.py` has one change: the engine names sections Hook, Peak,
  Build, Release and Reprise, but the arranger only recognised "chorus", so the
  arp track was always empty and Hook/Peak bars got the fallback drum pattern.
  A small `_canon()` alias table maps those names to chorus/prechorus/bridge.
* The Markov README quotes V->I = 0.59, but the shipped `DIATONIC_WEIGHTS`
  row for V is `(8,1,1,1,1,3,1)`, i.e. 0.5. The matrix is what runs.
* `contrib/jim-hill-softmod/audio_renderer.py` and `validate_goldfish.py` need
  `pendulum.py` and `arrangement.py` (the 56 genres), which were not in the
  upload, so they cannot run yet.
* Two copies of the Killer synth were uploaded. `killer-128` has PolyBLEP
  band-limited oscillators; `sardine_killer` has the naive ones its README says
  alias. The repo uses the `killer-128` version. A test keeps the top-level and
  `contrib/killer-128` copies identical.
* `heart.py` is the `sardine_killer` version, which already moves the DRONE
  rule ahead of AMBIENT/PAD (unreachable in the paper's order).
* The Killer prompt tags (genre, era, mood) come from the preset's classifier,
  so they describe the synth timbres, not the Markov song. Tempo, key and form
  are substituted from the real song. No AI service is called: the prompt is
  text for you (or `contrib/sardine-killer`'s `FilePromptGenerator`) to submit.
* `--render` takes about 30 s for a 12-bar song and a couple of minutes for the
  full 52-bar form. `contrib/killer-128/tests` need `pytest`.
* Still not read: R-B-Neo-Soul-Markov-Generator and midi-markov.

SunVox: File -> Import MIDI. Windows CE: generate on a PC, play on the device.

License: MIT (Lewis James Seals Jr).
