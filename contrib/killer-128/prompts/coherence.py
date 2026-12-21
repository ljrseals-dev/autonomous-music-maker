"""prompts/coherence.py - musical and stylistic coherence constraints."""
from __future__ import annotations

INCOMPATIBLE_PAIRS = [
    ("no drums", "percussive"),
    ("no drums", "driving"),
    ("no drums", "punchy"),
    ("1970s", "wavetable"),
    ("1970s", "FM digital"),
    ("1970s", "modern"),
    ("worn tape", "digital clarity"),
    ("worn tape", "clean and modern"),
    ("ambient", "aggressive"),
    ("drone", "driving"),
    ("drone", "aggressive"),
    ("cinematic", "lo-fi grit"),
    ("modern", "worn tape"),
    ("clean and modern", "lo-fi grit"),
]

TEMPO_MOOD_CONFLICTS = [
    ((150, 200), ["meditative", "brooding", "vast", "hazy"]),
    ((20, 55), ["aggressive", "driving", "urgent", "punchy"]),
]


def check_style(style: str) -> list[str]:
    parts = [p.strip().lower() for p in style.split(",")]
    violations: list[str] = []
    for a, b in INCOMPATIBLE_PAIRS:
        if a in parts and b in parts:
            violations.append(f"incompatible: {a!r} with {b!r}")
    bpm = None
    for p in parts:
        if p.endswith(" bpm"):
            try:
                bpm = int(p.split()[0])
            except ValueError:
                pass
    if bpm is not None:
        for (lo, hi), moods in TEMPO_MOOD_CONFLICTS:
            if lo <= bpm <= hi:
                for m in moods:
                    if m in parts:
                        violations.append(f"tempo {bpm} conflicts with mood {m!r}")
    return violations


def is_coherent(style: str) -> bool:
    return not check_style(style)
