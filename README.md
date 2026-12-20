# autonomous-music-maker

Pure-Python autonomous composer. Markov chains pick the harmony, melody,
rhythm and cadences; the result is a multi-track Standard MIDI File you can
open in SunVox, any DAW or any player. No dependencies (Python 3.9+).

```
python3 automusic.py                         # random 52-bar song -> song.mid
python3 automusic.py -s 42 --form short      # reproducible 12-bar sketch
python3 automusic.py --scale dorian --bpm 100 --chords --analyze
python3 -m unittest discover -s tests
```

Flags: `-o` output, `-s` seed, `--form short|song`, `--bpm`,
`--scale major|minor|dorian|mixolydian`, `--root` (MIDI note),
`--chords` (print chord chart), `--analyze` (entropy of each chain).

## How it works

| Layer | Chain | Notes |
|-------|-------|-------|
| Harmony | `diatonic_chain` | one chord per bar; V resolves to I with p=0.59 |
| Phrase ends | `cadence_chooser(section)` | verse -> V/iii, chorus -> I, bridge -> ii/iii/IV unresolved, outro -> I |
| Melody | `melodic_chain` | degrees; octave chosen nearest the last note for stepwise contour; bar starts and phrase ends snap to chord tones |
| Rhythm | `rhythmic_chain` | durations in ticks (960 PPQ) fill each bar |

Form `song`: intro 4, verse 8, chorus 8, verse 8, chorus 8, bridge 4, chorus 8,
outro 4. Tracks: tempo, pads, bass, lead, GM drums (channel 10). Every
component has its own RNG derived from the master seed, so a seed reproduces
the exact file.

## markov.py

Independent implementation of the API described in the
[ljrseals-dev/markov-music](https://github.com/ljrseals-dev/markov-music)
README: `WeightedChooser`, `MarkovChain` (builders, stationary distribution,
entropy rate, expected return time, JSON save/load incl. tuple states),
`HigherOrderMarkov`, and the four presets. One `rng.random()` draw per step.
Written from the README, not from that repo's source, so swap in the original
file if you prefer; the generator only uses the documented API.

## Status / not yet included

This repo was assembled when only `markov-music` could be read. The other
repos you listed (gm-helpers, endless-engine, R-B-Neo-Soul-Markov-Generator,
midi-markov, Markov) were not read, so nothing here is taken from them. Natural
next steps once they are available: learn transition tables from MIDI with
`midi-markov`, add the R&B/neo-soul chord vocabulary, use `gm-helpers` for
instrument maps, and drive the Endless Engine arranger.

SunVox: File -> Import MIDI. Windows CE: generate on a PC, play on the device.

License: MIT.
