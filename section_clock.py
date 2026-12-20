"""
section_clock.py
------------------
Persistent section clock (critique item #10).

The original script recomputed `section_index = int(sim_time / section_dur)`
every frame while `section_dur` itself depended on the *current* energy.
Because energy changes constantly, the effective section boundary moved
around retroactively, which could make the section index jump backwards or
skip forwards unpredictably.

This version fixes that by:
  * accumulating elapsed time explicitly (`section_elapsed += dt`), never
    dividing absolute simulation time by a live-varying duration
  * freezing the duration of a section the moment it *starts*, and only
    computing the duration for the *next* section when the current one ends
  * advancing with a `while` loop so it is correct even if `dt` is large
    (e.g. a single big jump, as can happen in the audio renderer or in
    fast-forwarded tests) -- the clock never skips over a section boundary
"""
from __future__ import annotations


class SectionClock:
    def __init__(self, base_duration: float = 7.5, min_factor: float = 0.7, max_factor: float = 1.3):
        assert base_duration > 0
        assert 0 < min_factor <= max_factor
        self.base_duration = base_duration
        self.min_factor = min_factor
        self.max_factor = max_factor

        self.section_index = 0
        self.section_elapsed = 0.0
        self.current_section_duration: float | None = None
        self.total_elapsed = 0.0
        self.transitions = 0  # count of section boundary crossings (for tests)

    def _duration_for(self, energy: float) -> float:
        """Higher energy -> shorter section (matches the original intent
        that high-energy pendulum motion should feel more urgent)."""
        e = max(0.0, min(1.0, energy))
        return self.base_duration * (self.max_factor - (self.max_factor - self.min_factor) * e)

    def reset(self, energy: float = 0.0):
        """Called on a genre change: start a fresh section clock so the new
        arrangement always begins at section 0, section-boundary-clean."""
        self.section_index = 0
        self.section_elapsed = 0.0
        self.current_section_duration = self._duration_for(energy)

    def clamp_to_length(self, arrangement_len: int):
        """Called after a shuffle (which changes order but not length) or
        any other arrangement mutation that might change length, so the
        index never points outside the arrangement."""
        if arrangement_len <= 0:
            self.section_index = 0
        else:
            self.section_index %= arrangement_len

    def advance(self, dt: float, energy: float, arrangement_len: int) -> int:
        """Advance the clock by dt seconds of *simulation* time and return
        the (possibly updated) section index. Independent of GUI frame rate
        or wall-clock time -- dt is whatever the caller says elapsed."""
        if arrangement_len <= 0:
            return 0
        if self.current_section_duration is None:
            self.current_section_duration = self._duration_for(energy)

        self.section_elapsed += dt
        self.total_elapsed += dt

        # while-loop (not a single division) so large dt jumps still cross
        # section boundaries one at a time, correctly, deterministically
        while self.section_elapsed >= self.current_section_duration:
            self.section_elapsed -= self.current_section_duration
            self.section_index = (self.section_index + 1) % arrangement_len
            self.transitions += 1
            # duration for the section we just entered is fixed *now*,
            # using the energy at the moment of entry -- not recomputed
            # every frame for the section already in progress
            self.current_section_duration = self._duration_for(energy)

        self.section_index %= arrangement_len
        return self.section_index
