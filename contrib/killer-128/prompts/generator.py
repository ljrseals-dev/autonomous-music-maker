"""prompts/generator.py - the prompt generator."""
from __future__ import annotations

import random

GENRE_BY_CHARACTER: dict[str, list[str]] = {
    "bass": ["synthwave", "darkwave", "EBM", "deep house", "trap", "drill", "techno"],
    "lead": ["synthwave", "prog electronic", "synth-pop", "outrun", "trance"],
    "pad": ["synthwave", "dream pop", "ambient", "new age", "cinematic"],
    "pluck": ["future bass", "synth-pop", "chillwave", "house", "downtempo"],
    "keys": ["synth-funk", "boogie", "80s pop", "smooth jazz"],
    "arp": ["trance", "synthwave", "krautrock", "electro", "berlin school"],
    "drone": ["drone", "dark ambient", "space music", "kosmische"],
    "ambient": ["ambient", "dark ambient", "drone ambient", "cinematic"],
    "brass": ["synth-funk", "80s pop", "fanfare synth", "boogie"],
    "strings": ["cinematic", "italo disco", "synth-pop", "orchestral synth"],
    "organ": ["gospel", "rock", "krautrock", "psychedelic"],
    "bell": ["ambient", "minimal", "new age", "cinematic"],
    "perc": ["industrial", "IDM", "breakbeat", "minimal techno"],
    "fx": ["sound design", "cinematic", "experimental", "field recording"],
    "noise": ["harsh noise", "industrial", "power electronics", "glitch"],
    "acid": ["acid house", "acid techno", "electro", "trance"],
    "glitch": ["glitch", "IDM", "experimental electronic", "clicks and cuts"],
    "theremin": ["sci-fi soundtrack", "psychedelic", "retro-futurism"],
    "formant": ["vocoder electro", "synth-funk", "robotic pop"],
    "sub": ["dub", "dubstep", "deep house", "808 trap"],
    "hoover": ["rave", "hardcore", "breakbeat hardcore", "jungle"],
    "vocal": ["synth-pop", "dream pop", "future pop"],
    "stab": ["house", "garage", "piano house", "rave"],
    "riser": ["trance", "big room", "cinematic", "epic soundtrack"],
    "impact": ["cinematic", "trailer music", "epic soundtrack"],
}

MOOD_BY_ENVELOPE: dict[str, list[str]] = {
    "padded": ["hazy", "expansive", "floating", "ethereal"],
    "percussive": ["punchy", "tight", "aggressive", "driving"],
    "plucky": ["crisp", "snappy", "staccato", "bright"],
    "droning": ["hypnotic", "brooding", "vast", "meditative"],
    "stabbing": ["urgent", "bold", "driving", "tense"],
    "sustained": ["warm", "singing", "glowing", "steady"],
    "evolving": ["shifting", "organic", "unfolding", "alive"],
    "gated": ["rhythmic", "syncopated", "chopped", "stuttering"],
    "swelling": ["crescendo", "releasing", "breathing", "building"],
}

TEXTURE_BY_WAVE: dict[str, list[str]] = {
    "sine": ["pure", "round", "glassy", "soft"],
    "tri": ["mellow", "woody", "hollow", "round"],
    "saw": ["buzzing", "rich", "fat", "harmonic"],
    "square": ["hollow", "reedy", "nasal", "chiptune-like"],
    "pulse": ["thin", "nasal", "retro", "chiptune-like"],
    "noise": ["breathy", "gritty", "hissing", "airy"],
    "wavetable": ["morphing", "digital", "metallic", "evolving"],
    "fm": ["glassy", "bell-like", "metallic", "digital"],
    "pm": ["metallic", "phasey", "digital", "glassy"],
    "additive": ["spectral", "harmonic", "organ-like", "shimmering"],
    "sample": ["sampled", "textured", "concrete", "layered"],
    "other": ["distinctive", "unusual", "characterful"],
}

TEMPO_BY_CHARACTER: dict[str, tuple[int, int]] = {
    "bass": (95, 140), "lead": (100, 135), "pad": (70, 110), "pluck": (100, 130),
    "keys": (80, 120), "arp": (120, 145), "drone": (40, 70), "ambient": (50, 80),
    "brass": (100, 125), "strings": (80, 120), "organ": (80, 120), "bell": (60, 90),
    "perc": (110, 150), "fx": (60, 120), "noise": (80, 160), "acid": (125, 140),
    "glitch": (90, 160), "theremin": (70, 100), "formant": (100, 125), "sub": (65, 140),
    "hoover": (150, 180), "vocal": (90, 130), "stab": (120, 140), "riser": (120, 150),
    "impact": (60, 110),
}

ERA_TAGS: dict[str, list[str]] = {
    "analog": ["1980s", "warm analog", "classic synth"],
    "lo-fi analog": ["1970s", "worn tape", "vintage hardware"],
    "acid analog": ["1980s", "TB-style", "squelchy"],
    "digital": ["1990s", "digital crisp", "FM-era"],
    "FM digital": ["1980s", "DX7 era", "FM digital"],
    "wavetable": ["1990s", "wavetable", "digital clarity"],
    "modern": ["modern", "contemporary", "clean mix"],
    "vintage": ["vintage", "retro", "old-school"],
    "80s digital": ["1980s", "digital", "sampler era"],
    "70s modular": ["1970s", "modular", "kosmische"],
    "cinematic": ["cinematic", "film score", "orchestral"],
}

PRODUCTION_TAGS = [
    "tape-saturated", "glued", "wide stereo", "dry and close",
    "sidechained", "analog warmth", "lo-fi grit", "clean and modern",
    "heavily processed", "roomy", "intimate", "big and ambient",
]
DRUM_FLAVOURS = [
    "with TR-808 drums", "with live-feel drums", "with sparse percussion",
    "no drums", "with LinnDrum", "with 909 drums",
]
ADJECTIVES = ["Molten", "Velvet", "Copper", "Hollow", "Neon", "Quiet", "Burning",
              "Glass", "Iron", "Silver", "Crimson", "Frozen", "Distant"]
NOUNS = ["Circuit", "Cathedral", "Signal", "Garden", "Engine", "Lantern", "Key",
         "Mirror", "Vessel", "Compass", "Beacon", "Chamber", "Threshold"]


def _pick(rng: random.Random, pool: list[str], k: int) -> list[str]:
    if not pool:
        return []
    return rng.sample(pool, min(k, len(pool)))


def _title(rng: random.Random) -> str:
    return f"{rng.choice(ADJECTIVES)} {rng.choice(NOUNS)} #{rng.randint(1, 99):02d}"


def _character_safe(c: str) -> str:
    return c if c in GENRE_BY_CHARACTER else "lead"


def _envelope_safe(e: str) -> str:
    return e if e in MOOD_BY_ENVELOPE else "sustained"


def _wave_safe(w: str) -> str:
    return w if w in TEXTURE_BY_WAVE else "other"


def _era_safe(e: str) -> str:
    return e if e in ERA_TAGS else "analog"


def _coherence_filter(tags: list[str], profile: dict) -> list[str]:
    wave = profile.get("wave", "saw")
    char = profile.get("character", "lead")
    env = profile.get("envelope", "sustained")
    out: list[str] = []
    for t in tags:
        if t == "no drums" and env in ("percussive", "stabbing", "gated"):
            continue
        if t in ("1970s", "worn tape") and wave in ("wavetable", "fm", "sample"):
            out.append("vintage hardware")
            continue
        if t in ("TR-808 drums", "with TR-808 drums") and char in ("ambient", "drone", "pad"):
            out.append("with sparse percussion")
            continue
        out.append(t)
    return out


def generate_suno(preset: dict, seed: int = 0, lyrics: bool = False) -> dict:
    prof = preset["semantic"]
    rng = random.Random(f"{preset['name']}:{seed}:suno")
    ch = _character_safe(prof["character"])
    env = _envelope_safe(prof["envelope"])
    wave = _wave_safe(prof["wave"])
    era = _era_safe(prof["era"])
    genres = _pick(rng, GENRE_BY_CHARACTER[ch], 2)
    moods = _pick(rng, MOOD_BY_ENVELOPE[env], 2)
    textures = _pick(rng, TEXTURE_BY_WAVE[wave], 2)
    era_tags = _pick(rng, ERA_TAGS[era], 1)
    drums = _pick(rng, DRUM_FLAVOURS, 1)
    prod = _pick(rng, PRODUCTION_TAGS, 2)
    lo, hi = TEMPO_BY_CHARACTER.get(ch, (90, 130))
    bpm = rng.randint(lo, hi)
    tags = genres + era_tags + moods + textures + drums + [f"{bpm} BPM"] + prod
    if (preset.get("normalized") or {}).get("reverb_0_1", 0) > 0.3:
        tags.append("cavernous reverb")
    if (preset.get("normalized") or {}).get("killer_mode_0_1", 0) > 0.5:
        tags.append("raw analog imperfection")
    tags = _coherence_filter(tags, prof)
    out = {
        "title": _title(rng),
        "style": ", ".join(tags),
        "description": (
            f"{prof['era']} {prof['character']}, {prof['envelope']} envelope, "
            f"{prof['wave']} wave"
        ),
        "seed": seed,
    }
    if lyrics:
        out["lyrics"] = (
            "[Verse]\nSignals bloom in copper light\nEvery wire remembers night\n"
            "[Chorus]\nHold the key, hold the key"
        )
    return out


def generate_udio(preset: dict, seed: int = 0, lyrics: bool = False) -> dict:
    prof = preset["semantic"]
    rng = random.Random(f"{preset['name']}:{seed}:udio")
    ch = _character_safe(prof["character"])
    env = _envelope_safe(prof["envelope"])
    wave = _wave_safe(prof["wave"])
    era = _era_safe(prof["era"])
    genre = random.choice(GENRE_BY_CHARACTER[ch]) if GENRE_BY_CHARACTER[ch] else "electronic"
    mood = random.choice(MOOD_BY_ENVELOPE[env])
    texture = random.choice(TEXTURE_BY_WAVE[wave])
    era_tag = random.choice(ERA_TAGS[era])
    lo, hi = TEMPO_BY_CHARACTER.get(ch, (90, 130))
    bpm = rng.randint(lo, hi)
    style = (
        f"A {era_tag} {genre} piece featuring a {texture} {ch}, "
        f"with a {env} feel. Around {bpm} BPM. {mood.capitalize()}, "
        f"with the {wave} character preserved throughout."
    )
    return {
        "title": f"{_title(rng)} (Udio mix)",
        "style": style,
        "description": (
            f"{prof['era']} {prof['character']}, {prof['envelope']} envelope, "
            f"{prof['wave']} wave"
        ),
        "seed": seed,
    }


def generate_for_preset(preset: dict, seed: int = 0, lyrics: bool = False) -> dict:
    return {
        "suno": generate_suno(preset, seed, lyrics),
        "udio": generate_udio(preset, seed, lyrics),
    }
