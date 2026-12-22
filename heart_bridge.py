"""heart_bridge.py - connects the 56-genre catalog and the composer to the Killer heart.

    GenreHeart(out_dir).create_genre("trap", seed=7)

does, in order:
  1. genre -> composer settings (tempo, mode, groove, drums, GM instruments)
  2. composes the song (automusic) and writes <slug>.mid
  3. renders it through the genre's Killer preset (killer_render) -> <slug>.wav
  4. classifies that preset with heart.classify and builds the Suno/Udio prompt:
     genre tags + heart's mood/texture/production vocabulary (heart's own genre,
     drum and BPM tags are dropped because the genre and the song decide those)
  5. submits prompt + reference WAV to every generator on heart.generators
     (e.g. contrib/sardine-killer FilePromptGenerator) and writes <slug>.genre.json

Heart's classifier stays the single source of truth for what a sound *is*; the
genre catalog decides what the song *should be*.
"""
import json
import os

import automusic
import genres
import heart
import killer_render
from heart import Heart, classify, make_prompt

KEYS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
_DROP = {t for pool in heart.GENRES.values() for t in pool} | set(heart.DRUMS)


def genre_prompt(g, composer, preset, seed=0, lyrics=False):
    g = genres.find(g)
    base = make_prompt(preset, seed, lyrics)
    key = KEYS[composer.root % 12]
    heart_tags = [t for t in base["style"].split(", ")
                  if t not in _DROP and not t.endswith(" BPM")]
    style = genres.tags(g) + heart_tags + [f"{composer.bpm} BPM", f"{key} {composer.scale_name}"]
    seen, out = set(), []
    for t in style:  # de-duplicate, keep order
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    base.update({
        "title": f"{g.name.replace(' / ', ' ')} #{seed}",  # no path separators: generators use it as a filename
        "style": ", ".join(out),
        "description": genres.prompt_body(g, composer.bpm, key, composer.scale_name),
        "genre": {"n": g.n, "name": g.name, "category": g.category, "slug": g.slug},
        "senses": genres.senses(g),
        "reference_artists": list(g.refs),  # metadata only; never put in the style line
        "song": {"seed": composer.seed, "bpm": composer.bpm, "key": key, "scale": composer.scale_name,
                 "drums": composer.drum_style, "swing": composer.swing, "programs": composer.programs,
                 "form": [{"section": k, "bars": n} for k, n in composer.form]},
    })
    return base


class GenreHeart(Heart):
    """Heart that starts from a genre instead of an intent string."""

    def create_genre(self, genre, seed=0, form=None, render=True, lyrics=False, variants=1):
        g = genres.find(genre)
        if g is None:
            raise ValueError(f"unknown genre {genre!r}")
        slug = g.slug
        mid = os.path.join(self.out_dir, f"{slug}.mid")
        argv = ["--genre", str(g.n), "-s", str(seed), "-o", mid]
        if form:
            argv += ["--form", form]
        comp = automusic.main(argv)
        preset = self.resolve(g.preset)
        wav = (killer_render.write_wav(os.path.join(self.out_dir, f"{slug}.wav"), comp.tracks, comp.bpm, seed)
               if render else None)
        prompts = [genre_prompt(g, comp, preset, seed + i, lyrics) for i in range(variants)]
        with open(os.path.join(self.out_dir, f"{slug}.genre.json"), "w") as f:
            json.dump({"preset": preset.to_dict(), "profile": classify(preset).__dict__,
                       "prompts": prompts}, f, indent=2, default=list)
        results = [gen.submit(p, reference_wav=wav) for gen in self.generators for p in prompts[:1]]
        return {"genre": g, "composer": comp, "midi": mid, "wav": wav, "preset": preset,
                "prompts": prompts, "generator_results": results}

    def create_all(self, seed=0, render=False, form="short"):
        """All 56 genres (MIDI + prompt; WAV only if render=True)."""
        return {g.n: self.create_genre(g, seed, form=form, render=render) for g in genres.GENRES}
