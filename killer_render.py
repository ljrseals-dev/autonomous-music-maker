"""killer_render.py - render a composed song through the Killer synth and
describe it as a Suno/Udio-style prompt.

    tracks (from automusic.Composer.compose) -> stereo WAV (killer_synth)
    Composer metadata + a Killer preset       -> prompt dict (heart.make_prompt)

Per-role Killer presets: pads = Drift Pad, bass = Killer Bass,
lead = Novelty Lead, drums = Kick / Noise Perc variants.
"""
import json
import re

import numpy as np

import heart
from killer_presets import PRESETS
from killer_synth import KillerSynth, Preset, SR, save_wav

PPQ = 960
KICK = Preset("Kick", {"Osc1 Wave": "sine", "Filter Cutoff": 220, "Env Attack": 0.002,
                       "Env Decay": 0.12, "Env Sustain": 0.0, "Env Release": 0.12})
SNARE = Preset("Snare", {**PRESETS["Noise Perc"].panel, "Filter Cutoff": 2200, "Env Decay": 0.14})
HAT = Preset("Hat", {**PRESETS["Noise Perc"].panel, "Filter Cutoff": 7500, "Filter Mode": "hp",
                     "Env Decay": 0.035, "Env Release": 0.04})
ROLES = {  # track name -> (preset, gain)
    "Pads": (PRESETS["Drift Pad"], 0.55),
    "Bass": (PRESETS["Killer Bass"], 0.9),
    "Lead": (PRESETS["Novelty Lead"], 0.7),
}
DRUM_MAP = {36: (KICK, 1.0, 36), 37: (SNARE, 0.4, 60), 38: (SNARE, 0.7, 60), 39: (SNARE, 0.55, 60),
            42: (HAT, 0.35, 60), 46: (HAT, 0.45, 60), 51: (HAT, 0.3, 60)}


def _place(out, chunk, start):
    i = int(start * SR)
    if i >= len(out):
        return
    n = min(len(chunk), len(out) - i)
    out[i:i + n] += chunk[:n]


def render_tracks(tracks, bpm, seed=0):
    """tracks: automusic.Track list with .notes = [(tick, dur_ticks, pitch, vel)]."""
    sec = lambda ticks: ticks / PPQ * 60.0 / bpm
    synth = KillerSynth(seed=seed)
    last = max((sec(t + d) for tr in tracks for t, d, _, _ in tr.notes), default=1.0)
    out = np.zeros((int((last + 4.5) * SR), 2), np.float32)
    cache = {}

    def note(preset, pitch, dur, vel):
        key = (preset.name, pitch, round(dur, 2), int(vel * 8))
        if key not in cache:
            cache[key] = synth.render_note(preset, pitch, dur, vel)
        return cache[key]

    for tr in tracks:
        if tr.name == "Drums":
            for t, d, pitch, vel in tr.notes:
                if pitch in DRUM_MAP:
                    preset, gain, midi = DRUM_MAP[pitch]
                    _place(out, note(preset, midi, 0.06, vel / 127) * gain, sec(t))
        elif tr.name in ROLES:
            preset, gain = ROLES[tr.name]
            for t, d, pitch, vel in tr.notes:
                _place(out, note(preset, pitch, max(0.08, sec(d)), vel / 127) * gain, sec(t))
    peak = float(np.abs(out).max())
    return out / peak * 0.89 if peak > 0.89 else out


def write_wav(path, tracks, bpm, seed=0):
    return save_wav(path, render_tracks(tracks, bpm, seed))


def song_prompt(composer, preset_name="Drift Pad", lyrics=False, tags=None):
    """Suno/Udio-style prompt built from the Killer profile of a preset, with the
    song's real tempo/key/form substituted for the random ones heart picks."""
    p = heart.make_prompt(PRESETS[preset_name], composer.seed, lyrics)
    keyname = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][composer.root % 12]
    mine = list(tags or [])  # the user's own style tags lead the line
    seen = {t.lower() for t in mine}
    tags = mine + [t for t in p["style"].split(", ")
                   if not re.fullmatch(r"\d+ BPM", t) and t.lower() not in seen]
    tags += [f"{composer.bpm} BPM", f"{keyname} {composer.scale_name}"]
    tags = [t for t in tags if t.lower() != "no drums"]  # the song always has drums
    if getattr(composer, "drum_style", "") == "boombap":
        tags.append("boom bap drums")
    p["style"] = ", ".join(tags)
    p["song"] = {"seed": composer.seed, "bpm": composer.bpm, "key": keyname,
                 "scale": composer.scale_name,
                 "form": [{"section": k, "bars": n} for k, n in composer.form],
                 "bars": sum(n for _, n in composer.form)}
    return p


def write_prompt(path_base, prompt):
    with open(path_base + ".prompt.json", "w") as f:
        json.dump(prompt, f, indent=2)
    txt = f"Title: {prompt['title']}\nStyle: {prompt['style']}\n{prompt['description']}\n"
    if "lyrics" in prompt:
        txt += "\n" + prompt["lyrics"] + "\n"
    with open(path_base + ".prompt.txt", "w") as f:
        f.write(txt)
    return path_base + ".prompt.json"
