"""styles.py - turn a Suno-style tag string into composer settings.

    parse_style("drone ambient, cinematic, hip hop, hazy")
    -> {"bpm": 80, "scale": "minor", "swing": 0.4, "drums": "boombap",
        "lead_scale": 0.5, "killer_preset": "Resonant Drone", "tags": [...]}

Rule-based and traceable, like the Killer classifier. Common typos in pasted
prompts ("hip hip", "yop") are normalised before matching.
"""
import re

FIXES = (("hip hip", "hip hop"), ("hiphop", "hip hop"), ("yop ", "top "))


def clean_tags(text):
    t = text.strip().rstrip(".")
    for bad, good in FIXES:
        t = re.sub(re.escape(bad), good, t, flags=re.I)
    t = re.sub(r"(?<![,\s])\s+(hip hop)", r", \1", t, flags=re.I)  # missing comma before genre
    t = re.sub(r"\bstyle and\b", "style,", t, flags=re.I)
    return [x.strip() for x in t.split(",") if x.strip()]


def parse_style(text):
    tags = clean_tags(text)
    low = " ".join(tags).lower()
    has = lambda *ks: any(k in low for k in ks)
    ambient = has("drone", "ambient", "hazy", "expansive", "ethereal", "dream")
    hiphop = has("hip hop", "boom bap", "trap", "lo-fi", "lofi", "rap")
    out = {"tags": tags, "drums": "four", "lead_scale": 1.0, "swing": 0.0,
           "killer_preset": "Resonant Drone" if has("drone") else "Drift Pad"}
    if hiphop:
        out.update(drums="boombap", swing=0.4, bpm=88, scale="minor")
    if ambient:
        out["lead_scale"] = 0.5
        out["bpm"] = 80 if hiphop else 72
        out.setdefault("scale", "dorian")
        if not hiphop:
            out["drums"] = "sparse"
    if has("cinematic", "epic", "dark", "minor", "moody"):
        out["scale"] = "minor"
    if has("bright", "happy", "uplifting", "major"):
        out["scale"] = "major"
    if has("vintage", "retro", "analog", "warm", "tape"):
        out["swing"] = max(out["swing"], 0.2)
    return out
