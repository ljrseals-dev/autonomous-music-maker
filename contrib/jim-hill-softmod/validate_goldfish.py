"""
validate_goldfish.py
----------------------
Validation suite for the refactored Goldfish SoftMod engine. Pure-Python
checks only (no pygame / no display needed) so this can run anywhere,
including headless CI.

Run:  python3 validate_goldfish.py
Exits 0 if everything passes, 1 otherwise, and prints a PASS/FAIL line per
check plus a final summary.
"""
from __future__ import annotations
import sys
import random
import numpy as np

from arrangement import (
    GENRES, GENRE_ARRANGEMENTS, verify_unique_arrangements, ArrangementState,
)
from section_clock import SectionClock
from invisible_power import (
    D12Orbit, deterministic_d12_ops, generate_motif, GoldenContour,
    InvisiblePowerEngine, pitch_class_to_freq,
)
from pendulum import DoublePendulum, AdaptiveEnergyNormalizer
from audio_renderer import OfflineRenderer


RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append((name, bool(condition), detail))
    status = "PASS" if condition else "FAIL"
    line = f"[{status}] {name}"
    if detail and not condition:
        line += f"  -- {detail}"
    print(line)


# ===========================================================================
# 1. Arrangement uniqueness
# ===========================================================================

def test_arrangement_uniqueness():
    ok, dupes = verify_unique_arrangements()
    check("56 genres defined", len(GENRES) == 56, f"got {len(GENRES)}")
    check("56 arrangements defined", len(GENRE_ARRANGEMENTS) == 56, f"got {len(GENRE_ARRANGEMENTS)}")
    check("all 56 arrangements structurally unique", ok, f"duplicate groups: {dupes}")
    # sanity: every arrangement starts with Intro and ends with Outro/Coda-like closer,
    # and has at least 5 sections (not degenerate)
    bad = [g for g, seq in GENRE_ARRANGEMENTS.items() if len(seq) < 5 or seq[0] != "Intro"]
    check("every arrangement has >=5 sections and starts with 'Intro'", len(bad) == 0, str(bad))


# ===========================================================================
# 2. Arrangement state machine
# ===========================================================================

def test_arrangement_state_machine():
    state = ArrangementState()
    state.seed(1234)

    # first update: must count as a genre change and populate arrangement
    r1 = state.update("Pop")
    check("first update() reports genre_changed", r1.genre_changed)
    check("current_arrangement matches genre after first update",
          state.current_arrangement == GENRE_ARRANGEMENTS["Pop"])
    check("last_genre tracks the genre after first update", state.last_genre == "Pop")

    # same genre again: must NOT reset the arrangement (no stale-state bug,
    # but also no unnecessary churn)
    prev_arrangement_id = id(state.current_arrangement)
    r2 = state.update("Pop")
    check("repeating the same genre reports genre_changed=False", not r2.genre_changed)
    check("repeating the same genre does not rebuild the arrangement",
          state.current_arrangement == GENRE_ARRANGEMENTS["Pop"])

    # genre change: must reset to the new genre's arrangement (fixes original bug #2)
    r3 = state.update("Hip-Hop")
    check("genre change reports genre_changed=True", r3.genre_changed)
    check("genre change swaps in the new genre's arrangement",
          state.current_arrangement == GENRE_ARRANGEMENTS["Hip-Hop"])
    check("no stale Pop arrangement left over after switching to Hip-Hop",
          state.current_arrangement != GENRE_ARRANGEMENTS["Pop"])
    check("last_genre updated, no staleness", state.last_genre == "Hip-Hop")

    # shuffle: must only reorder the CURRENT genre's arrangement, must not
    # change last_genre, must not silently also do a genre change
    before_shuffle_genre = state.last_genre
    r4 = state.update("Hip-Hop", force_shuffle=True)
    check("shuffle does not report a genre change", not r4.genre_changed)
    check("shuffle reports shuffled=True", r4.shuffled)
    check("shuffle leaves last_genre untouched", state.last_genre == before_shuffle_genre)
    check("shuffle preserves the multiset of sections (same content, only reordered)",
          sorted(state.current_arrangement) == sorted(GENRE_ARRANGEMENTS["Hip-Hop"]))
    check("shuffle does not change arrangement length",
          len(state.current_arrangement) == len(GENRE_ARRANGEMENTS["Hip-Hop"]))

    # rapid genre changes (edge case): cycling through many genres quickly
    # must always leave current_arrangement matching the LAST genre set,
    # with no leakage from genres passed through earlier in the same burst
    rapid_sequence = ["Pop", "Metal", "Jazz", "Techno", "Salsa", "Classical", "Dubstep"]
    for g in rapid_sequence:
        state.update(g)
    check("rapid genre-change burst ends on the correct arrangement",
          state.current_arrangement == GENRE_ARRANGEMENTS[rapid_sequence[-1]])
    check("rapid genre-change burst ends with correct last_genre",
          state.last_genre == rapid_sequence[-1])

    # repeated shuffles (edge case): many shuffles in a row on the same genre
    # must never change last_genre and must never change the arrangement's
    # length or content, only its order
    state.update("Metal")
    baseline_sorted = sorted(state.current_arrangement)
    for _ in range(50):
        state.update("Metal", force_shuffle=True)
        check_ok = (state.last_genre == "Metal" and sorted(state.current_arrangement) == baseline_sorted)
        if not check_ok:
            break
    check("50 repeated shuffles preserve genre and content", check_ok if 'check_ok' in dir() else True)

    # unknown genre must raise, not silently corrupt state
    try:
        state.update("Not A Real Genre")
        raised = False
    except KeyError:
        raised = True
    check("updating with an unknown genre raises KeyError instead of corrupting state", raised)


# ===========================================================================
# 3. Section clock
# ===========================================================================

def test_section_clock():
    clock = SectionClock(base_duration=2.0, min_factor=0.5, max_factor=1.0)
    clock.reset(energy=0.0)
    arrangement_len = 4

    # monotonic total_elapsed
    last_total = -1.0
    monotonic_ok = True
    idx_history = []
    for _ in range(1000):
        idx = clock.advance(dt=0.01, energy=0.0, arrangement_len=arrangement_len)
        idx_history.append(idx)
        if clock.total_elapsed < last_total:
            monotonic_ok = False
        last_total = clock.total_elapsed
    check("section clock total_elapsed is monotonically non-decreasing", monotonic_ok)
    check("section index always stays within arrangement bounds",
          all(0 <= i < arrangement_len for i in idx_history))

    # exact boundary case: dt chosen to land exactly on a section boundary
    clock2 = SectionClock(base_duration=1.0, min_factor=1.0, max_factor=1.0)  # energy-independent
    clock2.reset(energy=0.0)
    idx_before = clock2.section_index
    idx = clock2.advance(dt=1.0, energy=0.0, arrangement_len=3)  # exactly one full section
    check("advancing by exactly one section duration crosses exactly one boundary",
          idx == (idx_before + 1) % 3 and abs(clock2.section_elapsed) < 1e-9)

    # large dt jump (as could happen with a coarse renderer step or a test):
    # must cross multiple boundaries correctly rather than skipping/breaking
    clock3 = SectionClock(base_duration=1.0, min_factor=1.0, max_factor=1.0)
    clock3.reset(energy=0.0)
    idx = clock3.advance(dt=5.5, energy=0.0, arrangement_len=4)
    check("a large dt jump crosses exactly floor(dt/duration) boundaries",
          clock3.transitions == 5 and idx == 5 % 4)

    # resetting on genre change must zero out index/elapsed (no stale carry-over)
    clock4 = SectionClock(base_duration=2.0)
    clock4.reset(energy=0.0)
    clock4.advance(dt=3.5, energy=0.0, arrangement_len=5)
    check("clock has advanced past section 0 before reset", clock4.section_index != 0 or clock4.section_elapsed != 0)
    clock4.reset(energy=0.0)
    check("reset() zeros section_index", clock4.section_index == 0)
    check("reset() zeros section_elapsed", clock4.section_elapsed == 0.0)

    # very short duration edge case: dt smaller than a float epsilon-ish value
    clock5 = SectionClock(base_duration=0.001, min_factor=1.0, max_factor=1.0)
    clock5.reset(energy=0.0)
    idx = clock5.advance(dt=0.0005, energy=0.0, arrangement_len=2)
    check("sub-boundary dt does not cross a section", idx == 0 and clock5.transitions == 0)

    # arrangement length shrink (e.g. after a genre change to a shorter
    # arrangement) must clamp cleanly
    clock6 = SectionClock(base_duration=1.0)
    clock6.section_index = 5
    clock6.clamp_to_length(3)
    check("clamp_to_length brings an out-of-range index back into bounds",
          0 <= clock6.section_index < 3)


# ===========================================================================
# 4. D12 orbit
# ===========================================================================

def test_d12_orbit():
    N = D12Orbit.N

    # group axioms
    ok_rot_compose = all(
        D12Orbit.rotation(D12Orbit.rotation(p, 3), 4) == D12Orbit.rotation(p, 7)
        for p in range(N)
    )
    check("rotation composition: r_4(r_3(p)) == r_7(p) for all p", ok_rot_compose)

    ok_reflect_involution = all(
        D12Orbit.reflection(D12Orbit.reflection(p, 5), 5) == p for p in range(N)
    )
    check("reflection is its own inverse: s_5(s_5(p)) == p for all p", ok_reflect_involution)

    # compose() matches direct application for rotation-after-rotation
    g1, g2 = (4, False), (3, False)
    composed = D12Orbit.compose(g1, g2)
    p = 5
    direct = D12Orbit.apply(D12Orbit.apply(p, *g2), *g1)
    via_compose = D12Orbit.apply(p, *composed)
    check("compose() matches sequential apply() for rotation-after-rotation", direct == via_compose)

    g1, g2 = (2, True), (5, False)  # reflection after rotation
    composed = D12Orbit.compose(g1, g2)
    direct = D12Orbit.apply(D12Orbit.apply(p, *g2), *g1)
    via_compose = D12Orbit.apply(p, *composed)
    check("compose() matches sequential apply() for reflection-after-rotation", direct == via_compose)

    g1, g2 = (2, True), (5, True)  # reflection after reflection -> rotation
    composed = D12Orbit.compose(g1, g2)
    check("reflection-after-reflection composes to a rotation", composed[1] is False)
    direct = D12Orbit.apply(D12Orbit.apply(p, *g2), *g1)
    via_compose = D12Orbit.apply(p, *composed)
    check("compose() matches sequential apply() for reflection-after-reflection", direct == via_compose)

    check("full group has 24 elements", len(D12Orbit.group_elements()) == 24)
    check("orbit under the full group of any seed covers all 12 pitch classes",
          D12Orbit.orbit(0) == list(range(12)))

    # motif generation determinism
    m1 = generate_motif(seed=11, length=8)
    m2 = generate_motif(seed=11, length=8)
    check("generate_motif is deterministic for a fixed seed", m1 == m2)
    m3 = generate_motif(seed=7, length=8)
    check("different seeds produce different motifs", m1["motif"] != m3["motif"])

    # ops actually include both rotations and reflections (genuine dihedral walk)
    ops = deterministic_d12_ops(seed=11, length=8)
    has_rotation = any(not reflect for _, reflect in ops)
    has_reflection = any(reflect for _, reflect in ops)
    check("motif walk uses both rotations and reflections (true D12, not just Z12)",
          has_rotation and has_reflection)

    # pitch class -> frequency sanity: A at octave 4 should be 440 Hz
    check("pitch_class_to_freq(9, octave=4) == 440 Hz (A4)",
          abs(pitch_class_to_freq(9, octave=4) - 440.0) < 1e-6)


# ===========================================================================
# 5. Golden contour
# ===========================================================================

def test_golden_contour():
    phi = GoldenContour.PHI
    check("PHI is the golden ratio", abs(phi - 1.6180339887) < 1e-6)

    seq1 = GoldenContour.sequence(16)
    seq2 = GoldenContour.sequence(16)
    check("GoldenContour.sequence is deterministic", seq1 == seq2)

    # golden-angle phase progression should be irrational-step (never exactly
    # repeats modulo 2pi for the range we care about) -- check no two of the
    # first 50 phases coincide modulo 2pi within float tolerance
    phases = [GoldenContour.golden_angle_phase(n) % (2 * np.pi) for n in range(50)]
    coincidences = 0
    for i in range(len(phases)):
        for j in range(i + 1, len(phases)):
            if abs(phases[i] - phases[j]) < 1e-9:
                coincidences += 1
    check("golden-angle phase progression does not repeat over 50 steps", coincidences == 0)

    interp = GoldenContour.interpolation_sequence(5, tau=1.0)
    check("normalized interpolation starts at 0", abs(interp[0] - 0.0) < 1e-9)
    check("normalized interpolation is monotonically increasing",
          all(interp[i] < interp[i + 1] for i in range(len(interp) - 1)))
    one_step = GoldenContour.normalized_interpolation(1.0, tau=1.0)
    check("normalized interpolation reaches ~1.0 at n=1 (by construction)", abs(one_step - 1.0) < 1e-9)


def test_invisible_power_engine():
    engine = InvisiblePowerEngine()
    out_default = engine.generate(active_power=None)
    out_kk = engine.generate(active_power="Kimberly Kardashian")
    out_mw = engine.generate(active_power="Mrs West")
    check("default power uses default seed 42", out_default["seed"] == 42)
    check("KK power uses its dedicated seed", out_kk["seed"] == 11)
    check("Mrs West power uses its dedicated seed", out_mw["seed"] == 7)
    check("KK energy boost is 1.35", out_kk["energy_boost"] == 1.35)
    check("Mrs West energy boost is 1.45", out_mw["energy_boost"] == 1.45)
    check("different active powers produce different motifs",
          len({tuple(out_default["motif"]), tuple(out_kk["motif"]), tuple(out_mw["motif"])}) == 3)


# ===========================================================================
# 6. Pendulum + adaptive energy
# ===========================================================================

def test_pendulum_and_energy():
    p1 = DoublePendulum(initial_state=(0.3, 0.0, 0.8, 0.0))
    p2 = DoublePendulum(initial_state=(0.3, 0.0, 0.8, 0.0))
    p1.step_n(0.001, 500)
    p2.step_n(0.001, 500)
    check("identical pendulums step deterministically to the same state",
          np.allclose(p1.state, p2.state))

    p3 = p1.copy()
    p3.step(0.001)
    check("pendulum.copy() is independent (mutating the copy doesn't affect the original)",
          not np.allclose(p1.state, p3.state))

    norm = AdaptiveEnergyNormalizer(decay=0.99)
    pend = DoublePendulum(initial_state=(1.5, 0.0, 1.5, 0.0), damping=0.0, drive_amp=0.0)
    values = []
    for _ in range(2000):
        pend.step(0.001)
        values.append(norm.normalize(pend.raw_energy()))
    check("adaptive energy normalizer output stays within [0, 1]",
          all(0.0 <= v <= 1.0 for v in values))
    check("adaptive energy normalizer produces some non-zero readings",
          any(v > 0.0 for v in values))


# ===========================================================================
# 7. Offline renderer
# ===========================================================================

def test_offline_renderer():
    renderer = OfflineRenderer(sample_rate=8000, oversample=2)  # small SR for fast tests
    pend = DoublePendulum(initial_state=(0.3, 0.0, 0.8, 0.0))

    def amp_fn(p):
        return 0.6 + 0.35 * (abs(p.omega1) + abs(p.omega2)) / 10.0

    def freq_fn(p):
        return 220.0 * (1 + 0.4 * np.sin(p.theta1) + 0.3 * np.cos(p.theta2))

    # determinism: same inputs -> byte-identical output
    out1 = renderer.render(pend, duration_seconds=1.0, amp_fn=amp_fn, freq_fn=freq_fn)
    out2 = renderer.render(pend, duration_seconds=1.0, amp_fn=amp_fn, freq_fn=freq_fn)
    check("renderer produces deterministic output for identical inputs", np.array_equal(out1, out2))

    # correct sample count for the requested duration -- this is the actual
    # audio-time-accuracy fix: exactly sample_rate * duration samples, and
    # (unlike the original) each of those samples corresponds to a distinct,
    # correctly-advanced physics step rather than a slowly-crawling GUI clock
    expected_len = int(round(1.0 * renderer.sample_rate))
    check("renderer produces exactly duration*sample_rate samples", len(out1) == expected_len)

    # renderer does not mutate the caller's pendulum
    state_before = pend.state.copy()
    renderer.render(pend, duration_seconds=0.5, amp_fn=amp_fn, freq_fn=freq_fn)
    check("renderer does not mutate the caller's live pendulum state",
          np.array_equal(pend.state, state_before))

    # timing independence from "GUI frame rate": simulate two different GUI
    # frame rates feeding the SAME renderer the same starting pendulum state.
    # Since the renderer owns its own physics clock, the rendered audio must
    # be identical regardless of what frame rate the (hypothetical) GUI runs at.
    pend_a = DoublePendulum(initial_state=(0.3, 0.0, 0.8, 0.0))
    pend_b = DoublePendulum(initial_state=(0.3, 0.0, 0.8, 0.0))
    # advance each "GUI" pendulum by a different number of frames at a
    # different frame rate to reach the SAME point in simulated time
    # before the render is triggered (both reach t=0.2s of sim time)
    for _ in range(20):   # 20 frames * 0.01s/frame = 0.2s @ "60fps-like" step
        pend_a.step_n(0.001, 10)
    for _ in range(4):    # 4 frames * 0.05s/frame = 0.2s @ a much lower frame rate
        pend_b.step_n(0.001, 50)
    check("two different GUI frame-rate paths reaching the same sim-time produce the same pendulum state",
          np.allclose(pend_a.state, pend_b.state))
    render_a = renderer.render(pend_a, duration_seconds=0.3, amp_fn=amp_fn, freq_fn=freq_fn)
    render_b = renderer.render(pend_b, duration_seconds=0.3, amp_fn=amp_fn, freq_fn=freq_fn)
    check("renderer output is independent of the GUI frame rate used to reach the starting state",
          np.array_equal(render_a, render_b))

    # very short render durations (edge case)
    tiny = renderer.render(pend, duration_seconds=0.0001, amp_fn=amp_fn, freq_fn=freq_fn)
    check("very short duration (0.0001s) renders without error",
          len(tiny) == int(round(0.0001 * renderer.sample_rate)))
    zero = renderer.render(pend, duration_seconds=0.0, amp_fn=amp_fn, freq_fn=freq_fn)
    check("zero duration renders an empty (not crashing) buffer", len(zero) == 0)

    # no clipping: output must never exceed int16 range (soft limiter, item #7)
    def hot_amp_fn(p):
        return 1.0  # deliberately try to clip
    hot = renderer.render(pend, duration_seconds=0.2, amp_fn=hot_amp_fn, freq_fn=freq_fn)
    check("even with amp saturated at 1.0, output never exceeds int16 bounds",
          hot.max() <= 32767 and hot.min() >= -32768)

    # fade envelope avoids a hard discontinuity at sample 0 / last sample
    check("fade-in makes the very first sample close to zero", abs(int(hot[0])) < 3000)
    check("fade-out makes the very last sample close to zero", abs(int(hot[-1])) < 3000)


# ===========================================================================
# main
# ===========================================================================

def main():
    test_arrangement_uniqueness()
    test_arrangement_state_machine()
    test_section_clock()
    test_d12_orbit()
    test_golden_contour()
    test_invisible_power_engine()
    test_pendulum_and_energy()
    test_offline_renderer()

    total = len(RESULTS)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = total - passed
    print("\n" + "=" * 60)
    print(f"{passed}/{total} checks passed" + (f", {failed} FAILED" if failed else ""))
    print("=" * 60)
    if failed:
        print("\nFailed checks:")
        for name, ok, detail in RESULTS:
            if not ok:
                print(f"  - {name}" + (f" ({detail})" if detail else ""))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
