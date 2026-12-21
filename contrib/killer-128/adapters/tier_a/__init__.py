"""adapters.tier_a - modern open-source VST3/CLAP engines.

Tier A engines expose their parameter trees at runtime. Unlike Tier B (SQ8L),
which required a hand-written map, Tier A adapters can enumerate parameters
programmatically and only need to be told how to render.

The four engines targeted in Phase 3:

    surge_xt  - subtractive, FM, wavetable, Twist (Plaits-derived)
    vital     - wavetable, drag-and-drop modulation
    odin2     - subtractive, wavetable, PM, 13 filter types
    dexed     - DX7 FM, loads .syx cartridges

Cardinal (VCV Rack) is deferred to Phase 7 because its patch format is a graph,
not a parameter tree, and needs a different adapter pattern.
"""
